"""Iterated exact pool ILP (HiGHS). The pool IP is a relaxation of the full model, so its proven
optimum (or dual bound) is a valid LB. If its optimal solution is acyclic, it is globally optimal."""
import json, sys, time, pickle, math, random; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *; from reduce2 import reduce_strong, INF
from fastub import fast_repair, improve, minimalize
import numpy as np, highspy
mode, POOL, TH, ITL, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
UB0 = int(sys.argv[6]) if len(sys.argv) > 6 else None
d = json.load(open(__import__('instance').PATH)); rng = random.Random(1)
arcs, forced, fc = (reduce_strong if mode == 'red' else reduce_graph)(build(d))
cost = [a[2] for a in arcs]; n = len(arcs)
P = pickle.load(open(POOL, 'rb')); pool = set(P['pool']); best_sel = set(P['best_sel'])
assert is_acyclic(arcs, best_sel)
best_ub = sum(cost[i] for i in best_sel); lb = P.get('lb_proven', 0); T0 = time.time()
h = highspy.Highs(); h.setOptionValue('threads', TH); h.setOptionValue('mip_rel_gap', 0.0)
h.setOptionValue('log_to_console', True); h.setOptionValue('mip_min_logging_interval', 60.0) if False else None
for i in range(n): h.addVar(0, 0 if cost[i] >= INF else 1)
h.changeColsCost(n, np.arange(n, dtype=np.int32), np.array([min(c, 10**6) for c in cost], float))
h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kInteger]*n))
def add_rows(cs):
    for c in cs:
        idx = np.array(sorted(i for i in c if cost[i] < INF), dtype=np.int32)
        h.addRow(1.0, highspy.kHighsInf, len(idx), idx, np.ones(len(idx)))
add_rows(pool); it = 0
while True:
    it += 1
    h.setOptionValue('time_limit', ITL)
    v = np.zeros(n); v[list(best_sel)] = 1; hs = highspy.HighsSolution(); hs.col_value = list(v); h.setSolution(hs)
    t = time.time(); h.run(); info = h.getInfo(); st = h.modelStatusToString(h.getModelStatus())
    lb = max(lb, math.ceil(info.mip_dual_bound - 1e-6))
    x = h.getSolution().col_value; sol = {i for i in range(n) if x[i] > 0.5}
    feas = is_acyclic(arcs, sol)
    cand = minimalize(arcs, sol) if feas else improve(arcs, fast_repair(arcs, sol, find_cycles), rng)
    c = sum(cost[i] for i in cand)
    if c < best_ub: best_ub, best_sel = c, cand
    new = set() if feas else find_cycles(arcs, sol) - pool
    print(f'ITER {it} wall={time.time()-T0:.0f}s solve={time.time()-t:.0f}s pool={len(pool)} status={st} pool_obj={info.objective_function_value:.0f} '
          f'LB={lb+fc} UB={best_ub+fc} gap={(best_ub-lb)/(best_ub+fc)*100:.2f}% sol_acyclic={feas} new_cycles={len(new)}', flush=True)
    pickle.dump({'pool': pool | new, 'best_sel': best_sel, 'lb_proven': lb, 'fc': fc, 'last_sol': sol}, open(OUT, 'wb'))
    if lb >= best_ub: print('PROVEN OPTIMAL', best_ub + fc, flush=True); break
    add_rows(new); pool |= new
