"""Branch-and-cut (SCIP) for the weighted DFAS form of the cycle-repair model.
Cycle constraints are added lazily (integral solutions) and by exact separation (fractional LP solutions).
The final SCIP dual bound is a valid LB for the FULL model (all cycles), because SCIP only accepts
solutions that pass conscheck = acyclic residual graph."""
import json, sys, time, pickle, math; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *
from reduce2 import reduce_strong, INF
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from pyscipopt import Model, Conshdlr, quicksum, SCIP_RESULT, SCIP_PARAMSETTING
TL = float(sys.argv[1]); POOL = sys.argv[2]; OUT = sys.argv[3]
d = json.load(open(__import__('instance').PATH))
arcs, forced, fc = reduce_strong(build(d)); cost=[a[2] for a in arcs]; n=len(arcs)
nodes = sorted({a[0] for a in arcs} | {a[1] for a in arcs}); pos = {v:i for i,v in enumerate(nodes)}; N=len(nodes)
T = np.array([pos[a[0]] for a in arcs]); H = np.array([pos[a[1]] for a in arcs])
arc_of = {(T[i], H[i]): i for i in range(n)}
P = pickle.load(open(POOL,'rb')); assert P.get('fc', 0) == fc; pool = set(P['pool']); inc = P['best_sel']
m = Model(); m.setParam('limits/time', TL); m.setParam('display/freq', 500)
z = [m.addVar(vtype='B', obj=min(cost[i], 10**6), ub=(0 if cost[i] >= INF else 1), name=f'z{i}') for i in range(n)]
for c in pool: m.addCons(quicksum(z[i] for i in c) >= 1)
stats = {'lazy': 0, 'sepa': 0}
def vals(sol):
    return np.array([m.getSolVal(sol, z[i]) for i in range(n)])
def separate(x, maxcuts=150, eps=1e-6):
    w = np.maximum(x, 0) + 1e-9
    G = csr_matrix((w, (T, H)), shape=(N, N))
    heads = np.unique(H)
    dist, pred = dijkstra(G, directed=True, indices=heads, return_predecessors=True, limit=1.0)
    hidx = {h: k for k, h in enumerate(heads)}
    tot = np.array([w[i] + dist[hidx[H[i]], T[i]] for i in range(n)])
    out = []; seen = set()
    for i in np.argsort(tot):
        if not np.isfinite(tot[i]) or tot[i] >= 1 - eps: break
        k = hidx[H[i]]; cyc = [i]; cur = T[i]
        while cur != H[i]:
            p = pred[k, cur]; cyc.append(arc_of[(p, cur)]); cur = p
        f = frozenset(cyc)
        if f not in seen and f not in pool:
            seen.add(f); out.append(f)
            if len(out) >= maxcuts: break
    return out
def lazy(x):
    rem = {i for i in range(n) if x[i] > 0.5}
    return list(find_cycles(arcs, rem, limit=100))
class Cyc(Conshdlr):
    def conscheck(self, constraints, solution, checkintegrality, checklprows, printreason, completely):
        rem = {i for i in range(n) if self.model.getSolVal(solution, z[i]) > 0.5}
        return {'result': SCIP_RESULT.FEASIBLE if is_acyclic(arcs, rem) else SCIP_RESULT.INFEASIBLE}
    def _enfo(self, sol):
        x = vals(sol); cs = lazy(x)
        if not cs: return {'result': SCIP_RESULT.FEASIBLE}
        for c in cs:
            pool.add(c); stats['lazy'] += 1
            self.model.addCons(quicksum(z[i] for i in c) >= 1, removable=False)
        return {'result': SCIP_RESULT.CONSADDED}
    def consenfolp(self, constraints, nusefulconss, solinfeasible):
        return self._enfo(None)
    def consenfops(self, constraints, nusefulconss, solinfeasible, objinfeasible):
        return self._enfo(None)
    def conssepalp(self, constraints, nusefulconss):
        x = vals(None); cs = separate(x)
        if not cs: return {'result': SCIP_RESULT.DIDNOTFIND}
        for c in cs:
            pool.add(c); stats['sepa'] += 1
            row = self.model.createEmptyRowUnspec("cyc", lhs=1.0, rhs=None, local=False, removable=True)
            for i in c: self.model.addVarToRow(row, z[i], 1.0)
            self.model.addCut(row)
        return {'result': SCIP_RESULT.SEPARATED}
    def conslock(self, constraint, locktype, nlockspos, nlocksneg):
        for v in z: self.model.addVarLocksType(v, locktype, nlockspos, nlocksneg)
h = Cyc()
m.includeConshdlr(h, 'cycles', 'acyclicity', sepapriority=100, enfopriority=-100, chckpriority=-100,
                  sepafreq=1, needscons=True)
cons = m.createCons(h, 'acyclic', separate=True, enforce=True, check=True)
m.addPyCons(cons)
s = m.createSol(); 
for i in range(n): m.setSolVal(s, z[i], 1.0 if i in inc else 0.0)
print('incumbent accepted', m.addSol(s), sum(cost[i] for i in inc) + fc, flush=True)
from pyscipopt import Eventhdlr, SCIP_EVENTTYPE
class SaveSol(Eventhdlr):
    def eventinit(self): self.model.catchEvent(SCIP_EVENTTYPE.BESTSOLFOUND, self)
    def eventexec(self, event):
        b = self.model.getBestSol(); sel = {i for i in range(n) if self.model.getSolVal(b, z[i]) > 0.5}
        if is_acyclic(arcs, sel):
            pickle.dump({'pool': set(), 'best_sel': sel, 'fc': fc}, open(OUT + '.best', 'wb'))
            print('NEWBEST', sum(cost[i] for i in sel) + fc, flush=True)
m.includeEventhdlr(SaveSol(), 'savesol', '')
t = time.time(); m.optimize()
lb = math.ceil(m.getDualbound() - 1e-6) + fc
best = m.getBestSol(); sel = {i for i in range(n) if m.getSolVal(best, z[i]) > 0.5}
ub = sum(cost[i] for i in sel) + fc
print('STATUS', m.getStatus(), 'UB', ub, 'LB', lb, 'raw dual', m.getDualbound()+fc, 'gap %.2f%%' % ((ub-lb)/ub*100),
      'time %.1f' % (time.time()-t), 'nodes', m.getNNodes(), 'lazy', stats['lazy'], 'sepa', stats['sepa'], 'acyclic', is_acyclic(arcs, sel), flush=True)
pickle.dump({'pool': pool, 'best_sel': sel, 'lb': lb - fc, 'ub': ub}, open(OUT, 'wb'))
