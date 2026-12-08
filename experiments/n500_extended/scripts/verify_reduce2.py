import sys, random, itertools; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import networkx as nx
from dfas import *; from reduce2 import reduce_strong, INF
from verify_reduce import brute
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'src')); from timeline_repair.generators import generate_hard_timeline
def brute_orig(d):
    items = [('E', e['id'], e['remove_cost']) for e in d['events']] + [('D', (x['source'],x['target']), x['disable_cost']) for x in d['dependencies']]
    best = None
    for mask in range(1 << len(items)):
        S = [items[i] for i in range(len(items)) if mask >> i & 1]
        c = sum(s[2] for s in S)
        if best is not None and c >= best: continue
        re = {s[1] for s in S if s[0]=='E'}; dd = {s[1] for s in S if s[0]=='D'}
        G = nx.DiGraph(); G.add_nodes_from(e['id'] for e in d['events'] if e['id'] not in re)
        G.add_edges_from((x['source'],x['target']) for x in d['dependencies'] if x['source'] not in re and x['target'] not in re and (x['source'],x['target']) not in dd)
        if nx.is_directed_acyclic_graph(G): best = c
    return best
bad = tested = 0
NRUN = 300
for seed in range(NRUN):
    rng = random.Random(1000+seed); n = rng.randint(3, 6); m = rng.randint(n, min(n*(n-1), 10))
    d = generate_hard_timeline(n, m/n, seed)
    if len(d['events']) + len(d['dependencies']) > 15: continue
    r2, f2, c2 = reduce_strong(build(d)); tested += 1
    b2 = (brute(r2) if r2 else 0) + c2; b0 = brute_orig(d)
    if b0 != b2: bad += 1; print('MISMATCH', seed, b0, b2)
print('tested', tested, 'mismatches', bad)
