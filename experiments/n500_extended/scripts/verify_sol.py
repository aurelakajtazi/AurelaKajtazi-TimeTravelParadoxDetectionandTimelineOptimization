"""Map a reduced-graph arc selection back to events/dependencies and verify on the ORIGINAL timeline."""
import json, sys, pickle; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import networkx as nx
from dfas import *; from reduce2 import reduce_strong
def verify(mode, sel, out=None):
    d = json.load(open(__import__('instance').PATH))
    arcs, forced, fc = (reduce_strong if mode == 'red' else reduce_graph)(build(d))
    rem_e = {o[1] for i in sel for o in arcs[i][3] if o[0]=='E'} | {o[1] for o in forced if o[0]=='E'}
    dis_d = {o[1] for i in sel for o in arcs[i][3] if o[0]=='D'} | {o[1] for o in forced if o[0]=='D'}
    G = nx.DiGraph(); G.add_nodes_from(e['id'] for e in d['events'] if e['id'] not in rem_e)
    G.add_edges_from((x['source'], x['target']) for x in d['dependencies'] if (x['source'],x['target']) not in dis_d and x['source'] not in rem_e and x['target'] not in rem_e)
    c = sum(e['remove_cost'] for e in d['events'] if e['id'] in rem_e) + sum(x['disable_cost'] for x in d['dependencies'] if (x['source'],x['target']) in dis_d)
    ok = nx.is_directed_acyclic_graph(G)
    if out: json.dump({'instance': d['name'], 'cost': c, 'acyclic': ok, 'removed_events': sorted(rem_e), 'disabled_dependencies': sorted(map(list, dis_d))}, open(out, 'w'), indent=1)
    return ok, c, len(rem_e), len(dis_d)
if __name__ == '__main__':
    P = pickle.load(open(sys.argv[2], 'rb'))
    print(verify(sys.argv[1], P['best_sel'], sys.argv[3] if len(sys.argv) > 3 else None))
