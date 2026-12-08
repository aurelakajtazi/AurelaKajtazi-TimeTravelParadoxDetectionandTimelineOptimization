import json, sys, time, pickle, math; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *; import numpy as np, highspy
TL=float(sys.argv[1]); P=pickle.load(open(sys.argv[2],'rb')); pool=P['pool']; inc=P['best_sel']
d = json.load(open(__import__('instance').PATH))
arcs, forced, fc = reduce_graph(build(d)); cost=[a[2] for a in arcs]; n=len(arcs)
h = highspy.Highs(); h.setOptionValue('time_limit', TL); h.setOptionValue('threads', int(sys.argv[3]))
h.setOptionValue('mip_rel_gap', 0.0)
for i in range(n): h.addVar(0,1)
h.changeColsCost(n, np.arange(n,dtype=np.int32), np.array(cost,float))
h.changeColsIntegrality(n, np.arange(n,dtype=np.int32), np.array([highspy.HighsVarType.kInteger]*n))
for c in pool:
    idx=np.array(sorted(c),dtype=np.int32); h.addRow(1.0, highspy.kHighsInf, len(idx), idx, np.ones(len(idx)))
v=np.zeros(n); v[list(inc)]=1; hs=highspy.HighsSolution(); hs.col_value=list(v); h.setSolution(hs)
t=time.time(); h.run(); info=h.getInfo()
x=h.getSolution().col_value; sel={i for i in range(n) if x[i]>0.5}
print('HIGHS pool', len(pool), h.modelStatusToString(h.getModelStatus()), 'obj', info.objective_function_value, 'dual', info.mip_dual_bound, 'acyclic', is_acyclic(arcs, sel), 'time', time.time()-t, 'nodes', info.mip_node_count)
