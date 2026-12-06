"""Linear-time detection: equal to networkx / SciPy, finds every planted paradox."""
import random

import networkx as nx
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from timeline_repair.detection import (generate_large_timeline, detect_large, to_csr,
                                       iterative_tarjan_scc, kahn_is_acyclic)


def test_tarjan_and_kahn_equal_networkx():
    rng = random.Random(8)
    for _ in range(200):
        n = rng.randint(1, 60); m = rng.randint(0, 3 * n)
        src = np.array([rng.randrange(n) for _ in range(m)], dtype=np.int64)
        dst = np.array([rng.randrange(n) for _ in range(m)], dtype=np.int64)
        off, tgt = to_csr(n, src, dst)
        label = iterative_tarjan_scc(n, off, tgt)
        ours = sorted(sorted(np.flatnonzero(label == c).tolist()) for c in range(label.max() + 1))
        g = nx.DiGraph(); g.add_nodes_from(range(n)); g.add_edges_from(zip(src.tolist(), dst.tolist()))
        assert ours == sorted(sorted(c) for c in nx.strongly_connected_components(g))
        assert kahn_is_acyclic(n, off, tgt) == nx.is_directed_acyclic_graph(g)


def test_planted_paradoxes_large():
    tl = generate_large_timeline(100_000, planted_loops=10, planted_chronology=10, seed=1)
    res = detect_large(tl)
    assert res["causal_loops"] == 10 and res["chronology_violations"] == 10
    assert all(kind == 1 for _, _, kind in res["responsible"])     # the planted time travels
    A = csr_matrix((np.ones(len(tl["src"])), (tl["src"], tl["dst"])), shape=(tl["n"], tl["n"]))
    k, ref = connected_components(A, directed=True, connection="strong")
    assert len(set(zip(ref.tolist(), res["label"].tolist()))) == k == res["label"].max() + 1


def test_no_recursion_limit():
    n = 200_000
    off, tgt = to_csr(n, np.arange(n - 1), np.arange(1, n))
    assert iterative_tarjan_scc(n, off, tgt).max() + 1 == n
