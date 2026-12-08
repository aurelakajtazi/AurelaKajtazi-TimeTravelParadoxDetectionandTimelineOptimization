"""Stronger exact reductions for weighted DFAS (applied after reduce_graph):
 D1 (dominance) node w with a single in-arc b (cuttable): every cycle through an out-arc a of w passes b.
    If c_a >= c_b, cutting b instead of a is never worse -> a is made uncuttable (cost INF).
    Symmetric for a single out-arc. The dominating arc must be cuttable at the moment of the fixing.
 D2 (contraction) node w whose single in-arc (or out-arc) b=(x,w) is uncuttable: b is always present,
    so cycles through w correspond 1:1 to cycles through x; merge w into x.
 plus parallel-arc merging, self-loop forcing, SCC pruning and series reduction (reduce_graph)."""
import collections
from dfas import reduce_graph
INF = 10**9
def reduce_strong(arcs):
    forced_all, fcost_all = [], 0
    while True:
        arcs, forced, fcost = reduce_graph(arcs)
        forced_all += forced; fcost_all += fcost
        changed = False
        inn = collections.defaultdict(list); out = collections.defaultdict(list)
        for i, a in enumerate(arcs):
            out[a[0]].append(i); inn[a[1]].append(i)
        # D2 contraction first (one at a time)
        for w in list(inn):
            for single, side in ((inn[w], 'in'), (out[w], 'out')):
                if len(single) == 1 and arcs[single[0]][2] >= INF:
                    b = arcs[single[0]]; x = b[0] if side == 'in' else b[1]
                    if x == w: continue
                    new = []
                    for k, a in enumerate(arcs):
                        if k == single[0]: continue
                        t = x if a[0] == w else a[0]; h = x if a[1] == w else a[1]
                        new.append([t, h, a[2], a[3]])
                    arcs = new; changed = True; break
            if changed: break
        if changed: continue
        # D1 dominance fixing (sequential)
        for w in list(inn):
            for single, others in ((inn[w], out[w]), (out[w], inn[w])):
                if len(single) == 1 and arcs[single[0]][2] < INF:
                    cb = arcs[single[0]][2]
                    for k in others:
                        if k != single[0] and arcs[k][2] < INF and arcs[k][2] >= cb:
                            arcs[k] = [arcs[k][0], arcs[k][1], INF, []]; changed = True
        if not changed:
            return arcs, forced_all, fcost_all
