"""Ordering-based UB for weighted DFAS: cost(order) = sum of costs of backward arcs.
Insertion local search (move one node to its best position). Every order gives a feasible repair."""
import random, collections
def order_cost(order, arcs):
    pos = {v:i for i,v in enumerate(order)}
    return sum(a[2] for a in arcs if pos[a[0]] >= pos[a[1]])
def insertion_ls(order, arcs, rng, max_sweeps=50):
    out = collections.defaultdict(list); inn = collections.defaultdict(list)
    for a in arcs:
        out[a[0]].append((a[1], a[2])); inn[a[1]].append((a[0], a[2]))
    order = list(order)
    improved = True; sweeps = 0
    while improved and sweeps < max_sweeps:
        improved = False; sweeps += 1
        nodes = list(order); rng.shuffle(nodes)
        for v in nodes:
            pos = {u:i for i,u in enumerate(order)}
            p = pos[v]
            rest = order[:p] + order[p+1:]
            # cost of putting v at slot k in rest (before rest[k]); arcs to/from v
            # out-arc v->w is backward if w before v, in-arc u->v backward if u after v
            delta = [0]*(len(rest)+1)
            # base: v at slot 0: all in-arcs backward (u after v), out-arcs forward
            base = sum(c for _,c in inn[v])
            rp = {u:(i if i < p else i) for i,u in enumerate(rest)}
            for w,c in out[v]:
                # w at rest index j: v at slot k>j makes it backward -> add c for k >= j+1
                delta[rp[w]+1] += c
            for u,c in inn[v]:
                delta[rp[u]+1] -= c
            cur = base; best = base; bk = 0
            for k in range(1, len(rest)+1):
                cur += delta[k]
                if cur < best: best, bk = cur, k
            # current cost of v at p
            curk = p
            cc = base + sum(delta[1:curk+1])
            if best < cc:
                order = rest[:bk] + [v] + rest[bk:]
                improved = True
    return order
def order_from_removed(arcs, removed):
    import networkx as nx
    G = nx.DiGraph(); G.add_nodes_from({a[0] for a in arcs}|{a[1] for a in arcs})
    G.add_edges_from((a[0],a[1]) for i,a in enumerate(arcs) if i not in removed)
    return list(nx.topological_sort(G))
def removed_from_order(order, arcs):
    pos = {v:i for i,v in enumerate(order)}
    return {i for i,a in enumerate(arcs) if pos[a[0]] >= pos[a[1]]}
