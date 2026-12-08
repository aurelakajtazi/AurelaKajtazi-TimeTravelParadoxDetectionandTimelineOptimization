"""UB from a near-feasible pool solution: keep it, add the cheapest set of extra cuts that makes the graph
acyclic (small exact ILP on residual cycles), then drop redundant cuts."""
import sys, pickle, json; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix
from dfas import *; from reduce2 import reduce_strong, INF
from fastub import minimalize
from verify_sol import verify
mode, f = sys.argv[1], sys.argv[2]
d = json.load(open(__import__('instance').PATH))
arcs, forced, fc = (reduce_strong if mode == 'red' else reduce_graph)(build(d)); n = len(arcs)
P = pickle.load(open(f, 'rb')); sol = set(P['last_sol']); cost = np.array([min(a[2], 10**6) for a in arcs], float)
c0 = cost.copy(); c0[list(sol)] = 0
ub = np.array([0.0 if a[2] >= INF else 1.0 for a in arcs]); ub[list(sol)] = 0  # sol arcs already cut
pool = set(find_cycles(arcs, sol))
while True:
    P2 = list(pool); r = []; c = []
    for k, cy in enumerate(P2):
        for i in cy:
            if i not in sol: r.append(k); c.append(i)
    A = csr_matrix((np.ones(len(r)), (r, c)), shape=(len(P2), n))
    res = milp(c0, constraints=LinearConstraint(A, lb=1), integrality=np.ones(n), bounds=Bounds(0, ub), options={'time_limit': 300})
    extra = {i for i in range(n) if res.x[i] > .5}
    new = find_cycles(arcs, sol | extra) - pool
    if not new: break
    pool |= new
S = minimalize(arcs, sol | extra)
print('pool sol', sum(cost[i] for i in sol), 'extra', sum(cost[i] for i in extra), 'after minimalize', sum(cost[i] for i in S) + fc)
print('verify on original', verify(mode, S, 'sol_repaired.json'))
pickle.dump(S, open('repaired_sel.pkl', 'wb'))
