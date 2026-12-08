import sys; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix
from dfas import *; from reduce2 import INF
def exact(arcs):
    if not arcs: return 0
    n = len(arcs); cost = np.array([min(a[2], 10**6) for a in arcs], float)
    ub = np.array([0.0 if a[2] >= INF else 1.0 for a in arcs])
    pool = set(find_cycles(arcs, set()))
    while True:
        P = list(pool); r=[];c=[]
        for k, cy in enumerate(P):
            for i in cy: r.append(k); c.append(i)
        A = csr_matrix((np.ones(len(r)), (r, c)), shape=(len(P), n))
        res = milp(cost, constraints=LinearConstraint(A, lb=1), integrality=np.ones(n), bounds=Bounds(0, ub))
        sol = {i for i in range(n) if res.x[i] > .5}
        new = find_cycles(arcs, sol) - pool
        if not new: return round(res.fun)
        pool |= new
if __name__ == '__main__':
    from reduce2 import reduce_strong
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'src')); from timeline_repair.generators import generate_hard_timeline
    bad = 0
    for s in range(40):
        n = 20 + s * 2
        d = generate_hard_timeline(n, 2.5 if s % 2 else 3.0, 100 + s)
        r1, _, c1 = reduce_graph(build(d)); r2, _, c2 = reduce_strong(build(d))
        a, b = exact(r1) + c1, exact(r2) + c2
        print(n, a, b, 'OK' if a == b else 'MISMATCH', flush=True); bad += a != b
    print('mismatches', bad)
