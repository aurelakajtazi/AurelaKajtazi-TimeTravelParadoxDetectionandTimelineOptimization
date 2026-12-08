import json, sys, time, pickle, random; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *; from fastub import fast_repair, improve, minimalize
from reduce2 import reduce_strong, INF
import numpy as np, highspy
TL = float(sys.argv[1]); ITL = float(sys.argv[2]); OUT = sys.argv[3]
d = json.load(open(__import__('instance').PATH))
T0 = time.time(); rng = random.Random(0)
arcs, forced, fc = reduce_strong(build(d))
cost = [a[2] for a in arcs]; n = len(arcs)
pool = set(find_cycles(arcs, set()))
h = highspy.Highs(); h.setOptionValue('output_flag', False)
h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('threads', 2)
for i in range(n): h.addVar(0, 0 if cost[i] >= INF else 1)
h.changeColsCost(n, np.arange(n, dtype=np.int32), np.array([min(c, 10**6) for c in cost], float))
h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kInteger]*n))
def add_rows(cs):
    for c in cs:
        idx = np.array(sorted(i for i in c if cost[i] < INF), dtype=np.int32)
        h.addRow(1.0, highspy.kHighsInf, len(idx), idx, np.ones(len(idx)))
add_rows(pool)
best_sel = improve(arcs, fast_repair(arcs, set(), find_cycles), rng)
best_ub = sum(cost[i] for i in best_sel); lb = 0; it = 0; trace = []
while time.time() - T0 < TL:
    it += 1
    h.setOptionValue('time_limit', float(min(ITL, max(5, TL - (time.time() - T0)))))
    sol_vec = np.zeros(n); sol_vec[list(best_sel)] = 1
    hs = highspy.HighsSolution(); hs.col_value = list(sol_vec); h.setSolution(hs)
    h.run()
    info = h.getInfo(); st = h.getModelStatus()
    lb = max(lb, math.ceil(info.mip_dual_bound - 1e-6))
    x = h.getSolution().col_value
    sol = {i for i in range(n) if x[i] > 0.5}
    feas = is_acyclic(arcs, sol)
    cand = minimalize(arcs, sol) if feas else improve(arcs, fast_repair(arcs, sol, find_cycles), rng)
    c = sum(cost[i] for i in cand)
    if c < best_ub: best_ub, best_sel = c, cand
    trace.append((round(time.time()-T0, 1), lb+fc, best_ub+fc, len(pool)))
    print(f'it {it} t={time.time()-T0:.1f}s cycles={len(pool)} master_obj={info.objective_function_value:.0f} status={h.modelStatusToString(st)} LB={lb+fc} UB={best_ub+fc} gap={(best_ub-lb)/(best_ub+fc)*100:.2f}% feas={feas}', flush=True)
    pickle.dump({'pool': pool, 'best_sel': best_sel, 'lb': lb, 'trace': trace}, open(OUT, 'wb'))
    if lb >= best_ub: print('PROVEN OPTIMAL', best_ub + fc); break
    new = find_cycles(arcs, sol) - pool
    if not new and not feas: new = find_cycles(arcs, best_sel) - pool
    add_rows(new); pool |= new

pickle.dump({'pool': pool, 'best_sel': best_sel, 'lb': lb, 'trace': trace, 'fc': fc}, open(OUT, 'wb'))
