# Time-Travel Paradox Detection and Minimum-Cost Timeline Repair

[![tests](https://github.com/aurelakajtazi/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/actions/workflows/tests.yml/badge.svg)](https://github.com/aurelakajtazi/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/actions/workflows/tests.yml)
[![viewer](https://img.shields.io/badge/open-interactive%20viewer-6a4ce2)](https://aurelakajtazi.github.io/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/viewer/)
[![kaggle](https://img.shields.io/badge/run%20on-Kaggle-20beff)](https://www.kaggle.com/code/aurelakajtazi/notebookb3bcdfcbd6)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

Design and Analysis of Algorithms course project.

A timeline is a set of events connected by causes, and time travel can add causes that point back in time.
This project finds every paradox in such a timeline, explains why it happens, and repairs the timeline
at the **lowest possible price**. It also **proves** how close each repair is to the best one.

**Try it in the browser, no installation:**
[Timeline Paradox Viewer](https://aurelakajtazi.github.io/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/viewer/).
Explore the scenarios, see the optimality certificate of every benchmark instance, or type your own timeline
and get a proven cheapest repair.

---

## The answer to "how optimal is the solution?"

Minimum-cost repair is NP-hard, so no method is fast on every input. Instead of hoping a repair is good,
every result carries a certificate:

- **UB**: the price of a repair we actually found and checked;
- **LB**: a proven lower bound, so no repair can cost less;
- **gap** = (UB − LB) / UB: the true optimum is always between LB and UB.

| Instances | Result |
|---|---|
| 24 benchmark instances, 25–200 events | **24 / 24 proven optimal** (gap 0%) |
| hard_n300_d3_s1, 300 events, 900 dependencies | **proven optimal**: UB = LB = 235 |
| hard_n500_d3_s1, 500 events, 1,500 dependencies | UB 401, LB 359, **gap 10.5%** after about 90 s |
| hard_n500_d3_s1, supplementary experiment ([details](experiments/n500_extended/README.md)) | UB 390, LB 386, **gap 1.03%** (longer runs, HiGHS + SCIP) |
| strict model (all six operations), 12 instances up to 500 events | **12 / 12 proven optimal** |

So on the hardest instance our repair costs at most 10.5% more than the best possible repair, and that is a proof,
not an estimate. We do not claim that this one is optimal.

![UB and LB over time on the hardest instances](results/ilp_v3_bounds_over_time.png)

## What the project does

1. **Detects six kinds of paradox**, with the events involved and the dependency responsible:
   grandfather paradox, rule conflict, time-travel causal loop, ordinary causal loop,
   chronology violation, double presence (one person in two places in the same year).
2. **Repairs all of them together** at minimum price, with a choice of loop policy
   (`forbid` every loop, or `allow-consistent` loops closed by time travel).
3. **Lists the k cheapest alternative repairs**, each one proven, in cost order. A cut time travel can
   continue as a **branch timeline**.
4. **Scales detection to 1,000,000 events** in linear time.
5. **Checks every exact claim with an independent method** (brute force, a second implementation in JavaScript).

## Results from the Kaggle run

Every number below comes from the files in [`results/`](results) and [`checkpoints/`](checkpoints).

| Assignment question | Measured result |
|---|---|
| Are paradoxes detected correctly? | 1,000 timelines with planted paradoxes: precision = recall = F1 = 1.000 for loops (1,541), chronology violations (998) and logical contradictions (981). 0 false alarms on valid time travels ([table](results/detection_accuracy.csv)) |
| Which dependency is responsible? | Proven to exist in every loop (section 2 of the [model](docs/model.md)). Matched the planted dependency in all 1,541 loops |
| Minimum-cost repair | Proven optimal on 24 / 24 + 12 / 12 benchmark instances. Equal to brute force on all small random instances ([verification](results/independent_optimality_verification.csv)) |
| How far from the optimum? | Largest certified gap: 10.5% on the 500-event instance (1.03% in the [supplementary experiment](experiments/n500_extended/README.md)). 0% everywhere else ([certificates](results/ilp_v3_hardest.csv)) |
| Alternative timelines (maximum as input) | 5 cheapest repairs per instance, all proven. hard_n25_d3_s1: prices 49, 50, 50, 50, 51 ([table](results/k_best_alternatives.csv)) |
| Search effort | 6–12 candidate repairs examined per instance, while the number of possible repairs ranges from about 10^27 (25 events) to 10^397 (500 events). Dominance rules fix about a third of the decisions before the search |
| Several time travels and branching | 3 time travels at once: best repair price 7 (proven), 2 branch timelines, no loop in the main timeline or the branches |
| Scalability | Detection on 1,000,010 events and 2,921,163 dependencies in **1.225 s**. Measured time exponent 1.0 (1.0 = linear) |
| Greedy versus exact | On our counter-example greedy pays 4 and the optimum is 3: greedy overpays by 33% ([experiment](results/greedy_nonoptimal_experiment.json)) |

![Detection time grows linearly up to one million events](results/detection_scalability.png)

## Why repair everything together

Fixing paradoxes one at a time and adding up the prices is never cheaper, and it is often much more expensive,
because one change can remove several paradoxes. In [`09_all_kinds_at_once.timeline`](data/scenarios/09_all_kinds_at_once.timeline)
the cheapest fix of each paradox on its own costs 4 + 3 + 1 + 4 + 3 = **15**. The joint repair costs **8** and is
proven cheapest, because dropping event `E` removes the time-travel loop, the grandfather paradox and the
double presence at the same time.

## Methods

| Part | Algorithm | Guarantee |
|---|---|---|
| Causal loops | iterative Tarjan SCC on CSR arrays (no recursion limit) | exact, O(n + m) |
| Chronology, rules, double presence | one pass over links, rules and people | exact, linear |
| Responsible dependency | the link in each loop that goes furthest back in time (every loop has one) | exact, with proof |
| Minimum-cost repair | **ILP v3**: lazy cycle constraints, SCC decomposition, LP cutting planes with exact separation, dominance reductions, integer bounds, LP-guided rounding, local search | proven optimum, or certified UB / LB / gap |
| Repair of all six kinds | one hitting-set ILP over all findings | proven optimum, verified by brute force |
| Strict model | ILP with remove, erase, disable, delay, modify and block, plus the earliest-years theorem | proven optimum, verified by exhaustive search |
| Alternative timelines | ILP with no-good constraints | the k cheapest minimal repairs, proven, in cost order |
| Browser viewer | exact branch and bound in JavaScript | tested against the Python engine |

- Full model, proofs and bounds: [docs/model.md](docs/model.md)
- Why each choice was made and what else we considered: [docs/design_choices.md](docs/design_choices.md)
- What the project does **not** claim: [docs/limitations.md](docs/limitations.md)

## Writing a timeline

Timelines can be JSON (the dataset format) or a short text notation:

```text
@1900 A  | Prizren   | Ancestor          # year, id, place, people
@1930 B  | Prizren   | Parent
@2020 D  | Prishtina | Traveler
@1950 E  | Peja      | Traveler, Parent

A => B          # A causes B
D ~> E          # time travel from D back to E
E !! A          # E rules out A

price drop E 4          # what a repair may change, and its price
price cut D ~> E 7      # a change without a price is not allowed
```

## How to run

**Online:** open the [viewer](https://aurelakajtazi.github.io/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/viewer/).

**Kaggle:** open the [Kaggle notebook](https://www.kaggle.com/code/aurelakajtazi/notebookb3bcdfcbd6) (latest full run: Version 15; a copy is in [`notebook/`](notebook)), attach the dataset, then **Save Version → Save & Run All**
(about 35 minutes; Version 15 took 34). The last cell checks that every checkpoint was written by the same run and saves `environment.json`.

**Locally:**

```bash
pip install -r requirements.txt
pip install -e .
pytest -q                                  # 29 tests, about 20 s
timeline-repair data/scenarios/09_all_kinds_at_once.timeline --top 3
```

Output (shortened):

```text
Timeline: 09_all_kinds_at_once   loop policy: forbid-loops   consistent: False
  1. TIME-TRAVEL CAUSAL LOOP: events C, D, E
     responsible dependency: D -> E
  2. ORDINARY CAUSAL LOOP: events X, Y
     responsible dependency: Y -> X
  3. CHRONOLOGY VIOLATION: events H, G
     the effect (1950) happens before its cause (1990)
  4. GRANDFATHER PARADOX: events E, A
     E rules out A, yet A is among the causes of E
  5. DOUBLE PRESENCE: events E, G
     Parent would be in Peja and in Gjakova in 1950

Repair #1: price 8 (proven lowest price)
    cut link H -> G
    cut link X -> Y
    drop event E

Repair #2: price 9 (proven: no cheaper alternative was skipped)
    cut link H -> G
    cut link Y -> X
    drop event E
```

Other options: `--loops allow-consistent`, `--time-limit SECONDS`, `--save-report report.json`,
and `--tour` for a summary of every bundled scenario.

From Python:

```python
from timeline_repair.notation import load_timeline
from timeline_repair.paradox_types import classify_paradoxes, repair_all

data = load_timeline("data/scenarios/09_all_kinds_at_once.timeline")
report = classify_paradoxes(data, mode="forbid-loops")
best = repair_all(data, mode="forbid-loops", k=3)["repairs"]
```

## How the results are verified

| Claim | Independent check |
|---|---|
| ILP repair is optimal | exhaustive search on small instances |
| joint repair of all six kinds is optimal | brute force on 200 random timelines, under both loop policies |
| the k alternatives are the true k cheapest | brute-force list of minimal repairs on 200 small instances |
| strict ILP is optimal | exhaustive search over the same decisions |
| browser engine is correct | same paradox counts and same best price as Python on every scenario and 150 random timelines |

The tests run on every push ([GitHub Actions](https://github.com/aurelakajtazi/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/actions/workflows/tests.yml)).

## Repository structure

```text
src/timeline_repair/     Python package (the same code as the notebook)
  detection.py           linear-time detection for very large timelines
  paradox_types.py       six paradox kinds and their joint exact repair
  notation.py            the .timeline text format
  ilp_v1.py, ilp_v2.py   earlier solvers, kept for comparison
  ilp_v3.py              main solver with certified bounds
  strict_model.py        strict model and validator;  strict_ilp.py: its exact ILP
  alternatives.py        paradox report, k cheapest alternatives, branching
  generators.py          seeded instance generators;  exhaustive.py: brute-force references
  viewer_build.py        builds the viewer data from the solvers and results/
  cli.py                 command-line tool
tests/                   29 pytest tests
data/scenarios/          test scenarios (JSON and .timeline)
notebook/                the Kaggle notebook
results/, checkpoints/   outputs of the Kaggle run
docs/                    model, design choices, limitations
docs/viewer/             the interactive viewer (GitHub Pages)
```

## Limitations

In short: the densest 500-event instance is within 10.5% of optimal but not proven optimal within 90 s;
runs with a time limit can differ slightly between machines; the data is synthetic; memory is measured
for Python only. Details: [docs/limitations.md](docs/limitations.md).

## Author

Aurela Kajtazi, Design and Analysis of Algorithms course project. MIT licence.
