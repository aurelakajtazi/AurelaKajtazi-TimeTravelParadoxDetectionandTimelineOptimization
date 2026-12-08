"""Experimental exact solver for the cycle-repair model (min-cost mixed feedback vertex/arc set)
on hard_n500_d3_s1. Reformulated as weighted directed feedback ARC set on the split graph:
  event v  -> arc v_in -> v_out with cost remove_cost(v)
  dep (u,v)-> arc u_out -> v_in with cost disable_cost(u,v)
Every cycle of G corresponds 1:1 to a cycle of the split graph, so the two problems are identical.
"""
import json, sys, time, math, collections
import networkx as nx
from ortools.sat.python import cp_model

def build(data):
    arcs = []  # (tail, head, cost, [origin labels])
    for e in data['events']:
        if e.get('removable', True):
            arcs.append([('in', e['id']), ('out', e['id']), int(round(e['remove_cost'])), [('E', e['id'])]])
        else:
            arcs.append([('in', e['id']), ('out', e['id']), 10**9, []])
    for d in data['dependencies']:
        c = int(round(d['disable_cost'])) if d.get('can_disable', True) and not d.get('required') else 10**9
        arcs.append([('out', d['source']), ('in', d['target']), c, [('D', (d['source'], d['target']))] if c < 10**9 else []])
    return arcs

def reduce_graph(arcs):
    """Exact reductions for weighted DFAS. Returns reduced arcs, forced origins, forced cost."""
    forced, fcost = [], 0
    changed = True
    while changed:
        changed = False
        # merge parallel arcs (sum of costs: both must be cut to break cycles through the pair)
        par = {}
        for a in arcs:
            k = (a[0], a[1])
            if k in par:
                p = par[k]; p[2] = min(10**9, p[2] + a[2]); p[3] = p[3] + a[3]; changed = True
            else:
                par[k] = [a[0], a[1], a[2], list(a[3])]
        arcs = list(par.values())
        # self loops must be cut
        keep = []
        for a in arcs:
            if a[0] == a[1]:
                assert a[2] < 10**9
                forced += a[3]; fcost += a[2]; changed = True
            else:
                keep.append(a)
        arcs = keep
        # remove arcs not in any cycle (not inside an SCC)
        G = nx.DiGraph(); G.add_edges_from((a[0], a[1]) for a in arcs)
        comp = {}
        for i, s in enumerate(nx.strongly_connected_components(G)):
            for v in s: comp[v] = i
        keep = [a for a in arcs if comp[a[0]] == comp[a[1]]]
        if len(keep) != len(arcs): changed = True
        arcs = keep
        # series reduction: node w with exactly one in-arc and one out-arc -> one arc, cost = min
        indeg = collections.defaultdict(list); outdeg = collections.defaultdict(list)
        for i, a in enumerate(arcs):
            outdeg[a[0]].append(i); indeg[a[1]].append(i)
        dead = set(); new = []
        for w in list(indeg):
            if len(indeg[w]) == 1 and len(outdeg[w]) == 1:
                i, j = indeg[w][0], outdeg[w][0]
                if i in dead or j in dead or i == j: continue
                a, b = arcs[i], arcs[j]
                if a[0] == w or b[1] == w: continue
                best = a if a[2] <= b[2] else b
                new.append([a[0], b[1], best[2], list(best[3])])
                dead.add(i); dead.add(j); changed = True
                break   # one at a time keeps bookkeeping simple and exact
        if dead:
            arcs = [a for k, a in enumerate(arcs) if k not in dead] + new
    return arcs, forced, fcost

def bfs_cycle(adj, removed, s, t):
    """shortest path s->...->t in graph without removed arcs (unweighted), returns list of arc ids."""
    prev = {s: None}; q = collections.deque([s])
    while q:
        x = q.popleft()
        if x == t: break
        for (y, aid) in adj[x]:
            if aid in removed or y in prev: continue
            prev[y] = (x, aid); q.append(y)
    if t not in prev: return None
    path = []; x = t
    while prev[x] is not None:
        x, aid = prev[x][0], prev[x][1]; path.append(aid)
    return path

def find_cycles(arcs, removed, per_arc=True, limit=None):
    adj = collections.defaultdict(list)
    for i, a in enumerate(arcs):
        if i not in removed: adj[a[0]].append((a[1], i))
    cyc = set()
    for i, a in enumerate(arcs):
        if i in removed: continue
        p = bfs_cycle(adj, removed, a[1], a[0])
        if p is not None:
            cyc.add(frozenset(p + [i]))
            if limit and len(cyc) >= limit: break
    return cyc

def is_acyclic(arcs, removed):
    G = nx.DiGraph(); G.add_nodes_from({a[0] for a in arcs} | {a[1] for a in arcs})
    G.add_edges_from((a[0], a[1]) for i, a in enumerate(arcs) if i not in removed)
    return nx.is_directed_acyclic_graph(G)

def repair_ub(arcs, chosen):
    """make chosen feasible (greedy: cut cheapest arc on residual cycles), then drop redundant arcs."""
    sel = set(chosen)
    while True:
        cyc = find_cycles(arcs, sel, limit=200)
        if not cyc: break
        cnt = collections.Counter(a for c in cyc for a in c)
        best = max(cnt, key=lambda a: cnt[a] / arcs[a][2])
        sel.add(best)
    for a in sorted(sel, key=lambda a: -arcs[a][2]):
        sel.discard(a)
        if not is_acyclic(arcs, sel): sel.add(a)
    return sel
