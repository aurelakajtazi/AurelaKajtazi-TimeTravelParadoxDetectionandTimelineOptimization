# Time-Travel Paradox Detection and Minimum-Cost Timeline Repair

A Design and Analysis of Algorithms project. A timeline of historical events is a directed graph, and time
travels may add dependencies that point back in time. The project:

1. **detects paradoxes**: causal loops, chronology violations and logical contradictions, together with the
   events involved and the **responsible dependency**;
2. **repairs the timeline at minimum cost** (remove events, disable dependencies, delay, modify, block a time travel);
3. **proves how good the repair is**: every result comes with an upper bound (UB, a repair we found), a lower
   bound (LB, nothing can be cheaper) and a **certified gap** = (UB − LB) / UB;
4. lists the **k cheapest alternative timelines** and supports **branching** (a time travel creates a new timeline);
5. scales detection to **1,000,000 events** in linear time.

> **How optimal is our solution, whatever its complexity?** The repair problem is NP-hard. Even so, every
> instance up to 200 events is **proven optimal** (gap 0%). On the hardest instances the true optimum is
> guaranteed to lie between LB and UB, at most the reported gap away from our solution.

## Main results (Kaggle run)

| Question | Result |
|---|---|
| Are paradoxes detected correctly? | 1,000 timelines with planted paradoxes: precision = recall = F1 = 1.0 for loops, chronology and logical paradoxes. 100% correct consistent/inconsistent verdicts. No false alarms on valid time travels |
| Exact repair, cycle model | 24/24 benchmark instances (25–200 events) proven optimal. Equal to brute force on hundreds of random instances |
| Exact repair, strict model | 12/12 instances (25–500 events) proven optimal. Equal to exhaustive search on 2 × 400 random instances |
| Hardest instances (90 s) | hard_n300_d3_s1: gap 0–1.3% (proven optimal in some runs). hard_n500_d3_s1: UB 399, LB 355, **gap 11.0%** |
| Alternative timelines | 5 cheapest per instance (input `MAX_ALTERNATIVE_TIMELINES`), all proven. Only a handful of candidates examined out of 10^27–10^101 possible timelines ([table](results/k_best_alternatives.csv)) |
| Several time travels + branching | 3 simultaneous time travels, best repair cost 7 (proven), 2 branch timelines, no loop in main + branches |
| Scalability | Detection on 1,000,000 events / 2.9 million dependencies in about 1.2 s. Measured growth exponent ≈ 1.0 (linear) |
| Reproducibility | Full notebook "Save & Run All" in 39 min. All 15 checkpoints produced by the same run |

All numbers come from the files in [`results/`](results) and [`checkpoints/`](checkpoints).
Runs with a time limit can differ slightly (see [limitations](docs/limitations.md)).

![Detection scales linearly](results/detection_scalability.png)
![UB and LB over time on the hardest instances](results/ilp_v3_bounds_over_time.png)

## Methods

| Part | Algorithm | Guarantee |
|---|---|---|
| Causal loops | iterative Tarjan SCC (no recursion limit) | exact, O(n + m) |
| Chronology / logical checks | one pass over dependencies / rules | exact, O(m), O(r(n + m)) |
| Responsible dependency | largest backward-in-time dependency inside each loop (every loop has one) | exact |
| Minimum-cost repair | **ILP v3**: lazy cycle constraints, SCC decomposition, LP cutting planes with exact separation, dominance reductions, integer bounds, LP-guided rounding and local search | proven optimum, or certified UB / LB / gap |
| Strict model | ILP with all operations (remove, erase, disable, delay, modify, block), earliest-years theorem | proven optimum, verified by exhaustive search |
| Alternative timelines | ILP with no-good constraints (k cheapest minimal repairs) | proven, in cost order |
| Baselines | Greedy, Branch and Bound, exhaustive search | used for comparison and verification |

Full model, proofs and bounds: [docs/model.md](docs/model.md).

## Repository structure

```
src/timeline_repair/   Python package (same code as the notebook)
  alternatives.py      paradox report, k best alternatives, branching
  detection.py         linear-time detection for very large timelines
  ilp_v3.py            main repair solver with certified bounds (v1, v2 kept for comparison)
  strict_model.py      strict model + shared validator;  strict_ilp.py: its exact ILP
  generators.py        seeded instance generators;  exhaustive.py: brute-force references
  cli.py               command line tool
tests/                 pytest tests (exactness vs brute force, detection, alternatives)
data/scenarios/        the 8 JSON test scenarios (dataset)
notebook/              the Kaggle notebook
results/, checkpoints/ outputs of the Kaggle run (tables, figures, checkpoints)
docs/                  model and bounds, limitations
```

## How to run

**Kaggle (as reported):** open the notebook, attach the dataset, then **Save Version → Save & Run All** (about 40 min).

**Locally:**

```bash
pip install -r requirements.txt
pip install -e .
pytest                                    # about 20 s
python -m timeline_repair.cli data/scenarios/04_two_paradoxes.json
```

Example output:

```
PARADOX 1 (causal loop): events A, B, C   responsible dependency: C -> A (time_travel_causal, 1920 -> 1900)
PARADOX 2 (causal loop): events D, E, F   responsible dependency: F -> D (time_travel_causal, 1970 -> 1950)
Minimum-cost repair: cost 4, lower bound 4, gap 0.00%, proven optimal: True
```

From Python:

```python
import json
from timeline_repair import paradox_report, ilp_cycle_repair_v3, k_best_alternative_timelines

data = json.load(open("data/scenarios/04_two_paradoxes.json"))
print(paradox_report(data)["causal_paradoxes"])
result = ilp_cycle_repair_v3(data, time_limit=60)        # UB, LB, gap_percent, changes, ...
alternatives = k_best_alternative_timelines(data, k=5)
```

## Limitations

See [docs/limitations.md](docs/limitations.md). In short: the densest 500-event instance is not proven optimal
within 90 s (gap ≈ 11%), the data is synthetic, and memory is measured for Python only.

## Author

Aurela, Design and Analysis of Algorithms course project.
