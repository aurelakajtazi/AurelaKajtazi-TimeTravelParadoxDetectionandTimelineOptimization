"""Feasibility loop at a fixed cost level K (K = proven LB):
 find a repair hitting every pool cycle with cost <= K (no objective, so HiGHS stops at the first one).
 - acyclic  -> a feasible repair of cost <= K = LB, so it is GLOBALLY OPTIMAL.
 - cyclic   -> add the cycles it misses and repeat.
 - infeasible pool problem -> no repair of cost <= K exists, so LB >= K+1."""
import json, sys, time, pickle, random; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *; from reduce2 import reduce_strong, INF
from fastub import minimalize
import numpy as np, highspy
mode, POOL, K, TH, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
d = json.load(open(__import__('instance').PATH))
arcs, forced, fc = (reduce_strong if mode == 'red' else reduce_graph)(build(d))
cost = [a[2] for a in arcs]; n = len(arcs)
P = pickle.load(open(POOL, 'rb')); pool = set(P['pool'])
if 'last_sol' in P: pool |= find_cycles(arcs, P['last_sol'])
cut = [i for i in range(n) if cost[i] < INF]
h = highspy.Highs(); h.setOptionValue('threads', TH); h.setOptionValue('output_flag', False)
for i in range(n): h.addVar(0, 0 if cost[i] >= INF else 1)
h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kInteger]*n))
h.addRow(-highspy.kHighsInf, float(K - fc), len(cut), np.array(cut, dtype=np.int32), np.array([float(cost[i]) for i in cut]))
def add_rows(cs):
    for c in cs:
        idx = np.array(sorted(i for i in c if cost[i] < INF), dtype=np.int32)
        h.addRow(1.0, highspy.kHighsInf, len(idx), idx, np.ones(len(idx)))
add_rows(pool); T0 = time.time(); it = 0
while True:
    it += 1; t = time.time(); h.run(); st = h.modelStatusToString(h.getModelStatus())
    if h.getModelStatus() == highspy.HighsModelStatus.kInfeasible:
        print(f'IT {it} wall={time.time()-T0:.0f}s pool={len(pool)} INFEASIBLE at cost <= {K}: LB >= {K+1}', flush=True)
        pickle.dump({'pool': pool, 'lb_proven': K + 1 - fc, 'fc': fc}, open(OUT, 'wb')); break
    x = h.getSolution().col_value; sol = {i for i in range(n) if x[i] > 0.5}
    c = sum(cost[i] for i in sol) + fc
    if is_acyclic(arcs, sol):
        print(f'IT {it} wall={time.time()-T0:.0f}s ACYCLIC repair of cost {c} <= LB -> OPTIMAL', flush=True)
        pickle.dump({'pool': pool, 'best_sel': minimalize(arcs, sol), 'fc': fc}, open(OUT, 'wb')); break
    new = find_cycles(arcs, sol) - pool
    print(f'IT {it} wall={time.time()-T0:.0f}s solve={time.time()-t:.0f}s status={st} pool={len(pool)} cost={c} new_cycles={len(new)}', flush=True)
    add_rows(new); pool |= new
    pickle.dump({'pool': pool, 'last_sol': sol, 'fc': fc}, open(OUT + '.tmp', 'wb'))
