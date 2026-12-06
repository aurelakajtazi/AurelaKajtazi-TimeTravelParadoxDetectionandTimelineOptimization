"""Linear-time paradox detection for very large timelines (iterative Tarjan, Kahn, chronology)."""
# The earlier tarjan_scc is recursive: on a timeline with a causal chain longer
# than Python's recursion limit (about 1,000 calls) it stops with RecursionError.
# Here everything is iterative and works on arrays, so it scales to millions of
# events:
#   * iterative_tarjan_scc     O(n + m) time, O(n) memory   (no recursion)
#   * kahn_is_acyclic          O(n + m) time, O(n) memory
#   * chronology_violations    O(m)     time  (vectorised with numpy)
#   * responsible_dependencies O(m)     time  (one pass over the SCC labels)
# n = number of events, m = number of dependencies.

import math
import time
import tracemalloc
import numpy as np


def generate_large_timeline(n_events, deps_per_event=3, planted_loops=10,
                            planted_chronology=10, window=50, seed=0):
    """Array timeline for scalability tests (no JSON, no dicts: fits 1,000,000+ events).

    Events 0..n-1 are in time order (year = 1000 + index // 10).
    * a backbone i -> i+1 and random forward edges i -> j (i < j <= i + window): no loop
    * `planted_loops` backward time-travel edges, each inside its own segment of the
      timeline, so each one closes exactly one separate causal loop (known answer)
    * `planted_chronology` causal edges whose target year is earlier than the source
      year but that close no loop (target has no path back): known answer
    Returns dict with numpy arrays src, dst, year, kind (0 causal, 1 time travel).
    """
    rng = np.random.default_rng(seed)
    year = 1000 + np.arange(n_events) // 10
    src = [np.arange(n_events - 1)]
    dst = [np.arange(1, n_events)]
    extra = max(0, deps_per_event - 1) * n_events
    s = rng.integers(0, n_events - 1, extra)
    d = np.minimum(n_events - 1, s + rng.integers(1, window + 1, extra))
    src.append(s); dst.append(d)
    kind = [np.zeros(n_events - 1 + extra, dtype=np.int8)]

    # planted loops: segment k -> back edge from its end to its start
    seg = n_events // (planted_loops + 1)
    tt_s, tt_d = [], []
    for k in range(planted_loops):
        start = k * seg + seg // 4
        end = start + max(2, min(seg // 2, 2000))
        tt_s.append(end); tt_d.append(start)
    src.append(np.array(tt_s, dtype=np.int64)); dst.append(np.array(tt_d, dtype=np.int64))
    kind.append(np.ones(len(tt_s), dtype=np.int8))

    # planted chronology violations: new "isolated" events with an earlier year
    # (they only receive one edge, so they cannot be part of a loop)
    n_total = n_events + planted_chronology
    year = np.concatenate([year, np.full(planted_chronology, 999)])
    ch_s = rng.integers(0, n_events, planted_chronology)
    ch_d = np.arange(n_events, n_total)
    src.append(ch_s); dst.append(ch_d)
    kind.append(np.zeros(planted_chronology, dtype=np.int8))

    src = np.concatenate(src).astype(np.int64)
    dst = np.concatenate(dst).astype(np.int64)
    kind = np.concatenate(kind)
    keep = src != dst
    pairs = np.unique(np.stack([src[keep], dst[keep], kind[keep]], axis=1), axis=0)
    # drop duplicate (src, dst) pairs, keeping one
    _, first = np.unique(pairs[:, 0] * n_total + pairs[:, 1], return_index=True)
    pairs = pairs[first]
    return {"n": n_total, "src": pairs[:, 0], "dst": pairs[:, 1], "kind": pairs[:, 2].astype(np.int8),
            "year": year, "planted_loops": planted_loops, "planted_chronology": planted_chronology}


def to_csr(n, src, dst):
    """Compressed adjacency lists (offsets + targets), built in O(n + m)."""
    order = np.argsort(src, kind="stable")
    targets = dst[order]
    offsets = np.zeros(n + 1, dtype=np.int64)
    np.add.at(offsets, src + 1, 1)
    np.cumsum(offsets, out=offsets)
    return offsets, targets


def iterative_tarjan_scc(n, offsets, targets):
    """Tarjan's SCC algorithm with an explicit stack. Returns label[v] = component id."""
    off = offsets.tolist(); tgt = targets.tolist()
    index = [-1] * n; low = [0] * n; on_stack = [False] * n
    label = [-1] * n
    stack, counter, comp = [], 0, 0
    for root in range(n):
        if index[root] != -1:
            continue
        work = [(root, off[root])]
        index[root] = low[root] = counter; counter += 1
        stack.append(root); on_stack[root] = True
        while work:
            v, pos = work[-1]
            end = off[v + 1]
            while pos < end:
                w = tgt[pos]; pos += 1
                if index[w] == -1:                       # tree edge: go deeper
                    work[-1] = (v, pos)
                    index[w] = low[w] = counter; counter += 1
                    stack.append(w); on_stack[w] = True
                    work.append((w, off[w]))
                    break
                elif on_stack[w] and index[w] < low[v]:
                    low[v] = index[w]
            else:                                         # all successors done
                work.pop()
                if low[v] == index[v]:                    # v is the root of a component
                    while True:
                        w = stack.pop(); on_stack[w] = False; label[w] = comp
                        if w == v:
                            break
                    comp += 1
                if work:
                    u = work[-1][0]
                    if low[v] < low[u]:
                        low[u] = low[v]
    return np.array(label, dtype=np.int64)


def kahn_is_acyclic(n, offsets, targets):
    """Kahn's algorithm: True if the whole timeline has no causal loop."""
    indeg = np.bincount(targets, minlength=n).tolist()
    off = offsets.tolist(); tgt = targets.tolist()
    queue = [v for v in range(n) if indeg[v] == 0]
    seen = 0
    while queue:
        v = queue.pop()
        seen += 1
        for p in range(off[v], off[v + 1]):
            w = tgt[p]; indeg[w] -= 1
            if indeg[w] == 0:
                queue.append(w)
    return seen == n


def chronology_violations(src, dst, kind, year):
    """Causal (not time-travel) dependencies whose target happens before the source."""
    return np.flatnonzero((kind == 0) & (year[src] > year[dst]))


def responsible_dependencies(label, src, dst, kind, year):
    """For every causal loop (SCC with an internal edge): the dependency inside it
    with the largest jump back in time. Returns {component: edge position}."""
    inside = np.flatnonzero(label[src] == label[dst])
    jump = year[src[inside]] - year[dst[inside]]
    back = inside[jump >= 0]                  # every loop has at least one such edge
    best = {}
    for e in back[np.argsort(year[src[back]] - year[dst[back]] + 0.5 * kind[back], kind="stable")]:
        best[int(label[src[e]])] = int(e)     # sorted ascending, so the largest jump wins
    return best


def detect_large(tl):
    """Full detection on an array timeline. Returns counts and the responsible edges."""
    offsets, targets = to_csr(tl["n"], tl["src"], tl["dst"])
    label = iterative_tarjan_scc(tl["n"], offsets, targets)
    resp = responsible_dependencies(label, tl["src"], tl["dst"], tl["kind"], tl["year"])
    chrono = chronology_violations(tl["src"], tl["dst"], tl["kind"], tl["year"])
    sizes = np.bincount(label)
    return {"causal_loops": len(resp), "chronology_violations": len(chrono),
            "events_in_loops": int(sizes[list(resp)].sum()) if resp else 0,
            "responsible": [(int(tl["src"][e]), int(tl["dst"][e]), int(tl["kind"][e])) for e in resp.values()],
            "label": label}


def measure(fn, *args, memory=True, repeats=3):
    """Best wall time of `repeats` runs, and (separate run) peak Python memory in MiB."""
    dt = math.inf
    for _ in range(repeats):
        t = time.perf_counter(); out = fn(*args); dt = min(dt, time.perf_counter() - t)
    peak = None
    if memory:
        tracemalloc.start(); fn(*args); peak = tracemalloc.get_traced_memory()[1] / 2**20; tracemalloc.stop()
    return out, dt, peak
