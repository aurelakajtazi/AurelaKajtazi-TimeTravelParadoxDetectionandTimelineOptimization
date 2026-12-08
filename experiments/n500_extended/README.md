# Extra experiment: hard_n500_d3_s1 (sandbox only, not in Kaggle/GitHub)

Same instance (`generate_hard_timeline(500, 3.0, 1)`), same cycle-repair model (remove events / disable
dependencies so that no directed cycle remains). All numbers below were measured in this sandbox
(4 CPU cores, 16 GB RAM, HiGHS 1.16.1, SCIP via PySCIPOpt 6.3.0).

| Version | UB | LB | Certified gap | Time |
|---|---|---|---|---|
| Published (Kaggle V15, ILP v3) | 401 | 359 | 10.47% | ~90 s |
| ILP v3 re-run in this sandbox | 398 | 356 | 10.55% | 90 s |
| **This experiment** | **390** | **386** | **1.03%** | LB: 68 min HiGHS; UB: SCIP branch-and-cut |

Optimality is **not** proven: the optimum lies in [386, 390].

## What changed

1. **Split-graph reformulation (exact).** Event v becomes an arc v_in → v_out with cost remove_cost(v);
   dependency (u, v) becomes u_out → v_in with cost disable_cost. Cycles correspond 1:1, so the problem
   is a weighted directed feedback arc set with the same optimum.
2. **Stronger exact reductions** (`reduce2.py`): parallel-arc merging, self-loop forcing, SCC pruning,
   series contraction, dominance fixing (single in/out arc) and contraction of uncuttable arcs.
   1,585 → 1,123 free variables. Checked against brute force on 279 tiny instances and against exact ILP on
   40 instances with 20–98 events: 0 mismatches.
3. **Lower bound from a cycle-pool ILP.** Any set of directed cycles gives a relaxation of the full model
   (fewer constraints), so its proven optimum is a valid LB. The pool of 2,793 cycles
   (`solutions/lb386_cycle_pool.json`) was solved to optimality by HiGHS: 386 (206,641 nodes, 4,065 s).
   Two other pools (3,031 and 3,344 cycles) also gave 386.
4. **Upper bound from SCIP branch-and-cut** with lazy cycle constraints and exact separation of
   fractional cycles (shortest paths). Best repair: cost 390, 22 events removed, 97 dependencies disabled,
   verified acyclic on the ORIGINAL 500-event graph (`solutions/sol390.json`).

## Files

- `scripts/` – all code used (`dfas.py`, `reduce2.py`, `highs_pool.py`, `bnc2.py`, `verify_sol.py`, ...)
- `logs/` – raw solver logs of every run
- `solutions/` – best repairs (390, 391) and the LB certificate pool

## Attempts that did not close the gap

- Iterating the pool ILP (adding the cycles the 386-solution misses) gave 386 again twice (about 1 h per round).
- A feasibility search "is there a pool repair of cost <= 386?" (`feas_loop.py`) gave no answer in 2.2 h.
- SCIP branch-and-cut alone reached LB 377 / UB 390 after about 80 min, weaker than the pool LB.
So proving the exact optimum would need many more hours of compute and remains open.

## How to reproduce

```bash
pip install highspy pyscipopt          # in addition to requirements.txt
cd experiments/n500_extended/scripts
python verify_sol.py red ../solutions/sol390.pkl   # or check sol390.json directly
python highs_pool.py 7000 ../solutions/lb386_pool.pkl 2            # LB certificate (about 70 min)
```

These scripts are not part of the Kaggle notebook. The notebook (Version 15) keeps the 90-second ILP v3 results.
