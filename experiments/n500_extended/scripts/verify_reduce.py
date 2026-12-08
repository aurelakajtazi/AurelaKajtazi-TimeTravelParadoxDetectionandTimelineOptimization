import sys, random, itertools; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfas import *; from reduce2 import reduce_strong, INF
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'src')); from timeline_repair.generators import generate_hard_timeline
def brute(arcs):
    cut = [i for i,a in enumerate(arcs) if a[2] < INF]
    best = None
    for k in range(len(cut)+1):
        for S in itertools.combinations(cut, k):
            c = sum(arcs[i][2] for i in S)
            if best is not None and c >= best: continue
            if is_acyclic(arcs, set(S)): best = c
        # can't break early due to costs; continue
    return best
bad = 0
if __name__ != "__main__": sys.argv = [sys.argv[0], "0"]
for seed in range(int(sys.argv[1])):
    rng = random.Random(seed); n = rng.randint(4, 7); m = rng.randint(n, 2*n)
    d = generate_hard_timeline(n, m/n, seed)
    a0 = build(d)
    # brute on original split (events+deps) via original-graph enumeration is too big; use reduce_graph-only result as reference
    r1, f1, c1 = reduce_graph(a0); r2, f2, c2 = reduce_strong(a0)
    if len([a for a in r1 if a[2]<INF]) > 16: continue
    b1 = brute(r1) + c1; b2 = brute(r2) + c2 if r2 else c2
    if b1 != b2: bad += 1; print('MISMATCH', seed, b1, b2)
print('done, mismatches', bad)
