import collections, random
from order_ls import insertion_ls, order_cost, removed_from_order
def reach(adj, s, t, banned):
    seen = {s}; st = [s]
    while st:
        x = st.pop()
        if x == t: return True
        for y, aid in adj[x]:
            if aid in banned or y in seen: continue
            seen.add(y); st.append(y)
    return False
def topo(arcs, removed):
    nodes = {a[0] for a in arcs} | {a[1] for a in arcs}
    indeg = {v: 0 for v in nodes}; out = collections.defaultdict(list)
    for i, a in enumerate(arcs):
        if i not in removed: indeg[a[1]] += 1; out[a[0]].append(a[1])
    q = [v for v in nodes if indeg[v] == 0]; order = []
    while q:
        v = q.pop(); order.append(v)
        for w in out[v]:
            indeg[w] -= 1
            if indeg[w] == 0: q.append(w)
    return order if len(order) == len(nodes) else None
def fast_repair(arcs, chosen, find_cycles):
    sel = set(chosen)
    while True:
        cyc = find_cycles(arcs, sel, limit=300)
        if not cyc: break
        cnt = collections.Counter(a for c in cyc for a in c)
        sel.add(max(cnt, key=lambda a: cnt[a] / arcs[a][2]))
    return minimalize(arcs, sel)
def minimalize(arcs, sel):
    sel = set(sel)
    adj = collections.defaultdict(list)
    for i, a in enumerate(arcs): adj[a[0]].append((a[1], i))
    for i in sorted(sel, key=lambda i: -arcs[i][2]):
        # put arc i back if it closes no cycle: no path head->tail avoiding sel
        if not reach(adj, arcs[i][1], arcs[i][0], sel): sel.discard(i)
    return sel
def improve(arcs, sel, rng, rounds=3):
    best = set(sel); bc = sum(arcs[i][2] for i in best)
    for _ in range(rounds):
        o = topo(arcs, best)
        o = insertion_ls(o, arcs, rng)
        s = minimalize(arcs, removed_from_order(o, arcs))
        c = sum(arcs[i][2] for i in s)
        if c < bc: best, bc = s, c
        else: break
    return best
