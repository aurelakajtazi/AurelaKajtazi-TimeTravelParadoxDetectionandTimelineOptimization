# Why we built it this way

This document explains every major design decision in the project. For each one it gives
what we chose, what else we considered, why we rejected the alternatives, and where the evidence is.
All numbers come from the files in `results/` (produced by the Kaggle run) or from the tests in `tests/`.

Interactive version of the results: [Timeline Paradox Viewer](https://aurelakajtazi.github.io/AurelaKajtazi-TimeTravelParadoxDetectionandTimelineOptimization/viewer/).

---

## 1. Modelling the timeline

### 1.1 A timeline is a directed graph

**Choice.** Events are vertices (with a year, a place and the people involved). "A causes B" is a
directed edge. A time travel is an edge that may point back in time. "A rules out B" is a separate rule,
not an edge.

**Alternatives.** A list of events sorted by year; a logic/constraint program only.

**Why.** Every paradox in the assignment is a graph property: a causal loop is a directed cycle,
a chronology violation is an edge that runs backwards in time, and a grandfather paradox is a rule whose
excluded event is an ancestor of the event that excludes it. A graph also gives us linear-time
algorithms (Tarjan, Kahn) for detection. A sorted list cannot represent loops at all.

### 1.2 Time travel is not a paradox on its own

**Choice.** A backwards edge is allowed. It becomes a paradox only when it closes a loop.

**Why.** Otherwise every time-travel story would be "inconsistent", and the detector would report
false alarms. Scenarios `02` and `03` in `data/scenarios/` differ only in this point. On 1,000 planted
timelines the detector raised **0 false alarms on valid time travels** (`results/final_results_table.csv`).

### 1.3 Two loop policies instead of one

**Choice.** `forbid-loops` (every causal loop is a paradox) and `allow-consistent-loops`
(a loop closed by time travel is accepted when it is self-consistent; only ordinary loops are paradoxes).

**Why.** Physics and fiction disagree on whether a self-consistent loop (the "bootstrap" case) is a
paradox. Instead of hiding that choice, we make it an explicit input and show that the repair changes
with it. The viewer has a toggle, and both policies are verified against brute force
(`tests/test_paradox_types.py`).

### 1.4 Six named paradox kinds

**Choice.** grandfather paradox, rule conflict, time-travel causal loop, ordinary causal loop,
chronology violation, double presence (the same person in two places in the same year).

**Why.** A user needs to know *what kind* of problem they have, not only that the graph is not acyclic.
Each kind has a precise definition (`src/timeline_repair/paradox_types.py`) and a fixed set of repairs.

---

## 2. Detecting paradoxes

### 2.1 Iterative Tarjan instead of recursive DFS or cycle enumeration

**Choice.** Strongly connected components with an iterative Tarjan over CSR arrays (NumPy).

**Alternatives.**
- Recursive DFS: simplest, but Python stops at its recursion limit.
- `networkx.simple_cycles` (Johnson's algorithm): lists *every* cycle, and there can be exponentially many.

**Why.** We only need to know *which events are inside a loop*, and SCCs answer that in O(n + m).
The notebook shows a chain longer than the current recursion limit: the recursive version fails and
the iterative version does not. Measured on Kaggle: **1,000,010 events and 2,921,163 dependencies in
1.225 s**, with a time exponent of **1.0** from 1,000 to 1,000,010 events (`results/detection_scalability.csv`,
`results/complexity_table.csv`). An exponent of 1.0 means linear time.

### 2.2 Naming the responsible dependency with a proof, not a heuristic

**Choice.** In each loop we report the dependency that goes back in time furthest.

**Why it is always possible.** Going once around a loop, the year changes sum to zero, so at least one
dependency in the loop has `year[target] ≤ year[source]`. That dependency is the one that "breaks time".
This is a short theorem, so the answer is never a guess. On 1,541 planted loops the reported responsible
dependency matched the planted one every time (`results/detection_accuracy.csv`).

### 2.3 Measuring accuracy with planted paradoxes

**Choice.** Generate timelines, plant known paradoxes, and compute precision, recall and F1.

**Why.** "It found some paradoxes" is not evidence. With planted ground truth we can count misses and
false alarms. Result: F1 = 1.000 for loops (1,541), chronology violations (998) and logical
contradictions (981). We also state the limit of this result: it holds for the modelled kinds only
(`docs/limitations.md`).

---

## 3. Repairing at minimum cost

### 3.1 An exact integer program, not a greedy rule or a metaheuristic

**Choice.** Minimum-cost repair is a weighted hitting-set problem: choose changes (drop an event, cut a
link) so that every paradox is hit by at least one change, at minimum total price. We solve it as an
integer linear program (ILP).

**Alternatives.**
- Greedy (always fix the cheapest-looking thing first).
- Simulated annealing or a genetic algorithm.
- Brute force over all subsets.

**Why.**
- Greedy is not optimal. Our counter-example (`results/greedy_nonoptimal_experiment.json`) costs 4 with
  greedy and 3 at the optimum, a 33% overpayment.
- Metaheuristics give a good solution but **no proof** of how good it is. The professor's question is
  "how far is the solution from the optimum?", and only a method with a lower bound can answer it.
- Brute force is exact but impossible at scale: after reductions the 300-event instance still has
  2^816 (about 10^245) candidate repairs (`results/ilp_v3_hardest.csv`). We keep brute force, but only
  as an independent checker on small instances.

### 3.2 Lazy cycle constraints

**Choice.** Start with no loop constraints, solve, look for loops that survive the repair, add only those,
and repeat.

**Why.** A dense graph can have exponentially many cycles, so writing all of them down is impossible.
Each intermediate ILP is a relaxation, so its optimum is a valid **lower bound**. When the repair it
returns has no loop left, that repair is optimal. This is the classic row-generation idea, and it gives
both a feasible repair and a proof at the same time.

### 3.3 Reporting a certified gap

**Choice.** Every result reports UB (the price of a repair we actually found), LB (a proven bound:
no repair is cheaper) and gap = (UB − LB) / UB.

**Why.** It turns "we think this is good" into a guarantee: the true optimum is always in [LB, UB].
When the time limit stops the search, we still know the worst case. Results: **24 of 24** benchmark
instances (25 to 200 events) and the 300-event instance are proven optimal (gap 0%). The 500-event
instance ends with UB 401, LB 359, gap **10.5%**, so our repair is at most 10.5% more expensive than the
best possible one. We do not claim it is optimal.

### 3.4 Why three versions of the solver (v1, v2, v3)

Each version fixes a measured weakness of the previous one. Nothing was added "just in case".

| Version | Problem it fixes | What it adds |
|---|---|---|
| v1 | baseline | ILP with lazy cycle rows |
| v2 | weak lower bound on large instances | LP cutting planes with exact separation (shortest paths on a split graph), dominance reductions, integer rounding of the LB |
| v3 | upper bound stuck on the 500-event instance (v2: UB 413) | LP-guided rounding after every LP round, time-capped integer rounds that grow by 1.5×, 1-swap local search |

On the 500-event instance v3 lowered the UB from 413 to 401 (`results/ilp_v3_hardest.csv`). The final
certificate combines the best bounds of v2 and v3, because both are valid.

### 3.5 Dominance reductions

**Choice.** Before the search, fix decisions that can never be needed:
- never cut a link if dropping one of its endpoints is not more expensive;
- never drop an event that has a single incoming or outgoing link which is cheaper to cut.

**Why.** Both rules keep at least one optimal solution (any solution that uses the forbidden change can be
swapped for a cheaper or equal one), so they are exact. They fix about 32–34% of the decisions on the hardest
instances, which shrinks the search.

### 3.6 Integer costs give a stronger bound

**Choice.** With integer prices, LB is rounded up (⌈LP⌉) and the solver is told to look only for
solutions with cost ≤ UB − 1.

**Why.** A repair costing 358.2 does not exist when all prices are integers, so 359 is also a valid bound.
This costs nothing and can close the last unit of the gap.

### 3.7 Solver: SciPy `milp` (HiGHS)

**Choice.** HiGHS through `scipy.optimize.milp` and `linprog`.

**Alternatives.** Gurobi or CPLEX (commercial licences), PuLP/CBC or OR-Tools (extra installs).

**Why.** SciPy is already on Kaggle, so the notebook runs with "Run All" and no licence or installation.
HiGHS is a modern open-source MILP solver, and it reports a proven dual bound, which we need for the certificate.

---

## 4. Repairing every paradox kind together

### 4.1 One joint optimization instead of one repair per paradox

**Choice.** All findings (loops, rule conflicts, chronology violations, double presence) go into one
hitting-set ILP. Each finding becomes one or more rows that say "at least one of these changes must happen".

**Why.** Fixing paradoxes one at a time and adding up the prices can only cost the same or more,
because one change often fixes several paradoxes. In the viewer's default timeline, dropping event `E`
(price 4) removes a time-travel loop, a grandfather paradox and a double presence at once, and it is
proven cheapest. A paradox-by-paradox repair cannot see this.

### 4.2 Only priced changes are allowed

**Choice.** A change can be used only if the timeline gives it a price (`price drop A 10`,
`price cut A ~> B 5`).

**Why.** It makes the assumptions visible. If a change has no price, the solver cannot use it,
so it never "repairs" something by deleting an event the user considers fixed.

### 4.3 A separate strict model with all operations

**Choice.** Besides drop/cut, a strict model also allows delaying an event, modifying an event so its
rules no longer apply, and blocking a time travel.

**Why.** Some repairs are more natural than deleting. We keep this model separate so the main model stays
small and fast. It has one important theorem: once the dropped, cut and blocked sets are fixed, the
cheapest valid years are simply the earliest years that respect every cause. So the exact search only
decides *which* events move, not *where* they move. The strict ILP equals exhaustive search on small
instances and is proven optimal on all 12 benchmark instances up to 500 events
(`results/strict_ilp_comparison.csv`).

---

## 5. Alternative timelines

### 5.1 k best repairs with no-good constraints

**Choice.** After finding repair S, add Σ_{j∈S} x_j ≤ |S| − 1 and solve again. Repeat up to k times
(k is an input).

**Alternatives.** Random restarts; perturbing the prices.

**Why.** The constraint forbids S and every repair that contains S. With positive prices, the next optimum
is therefore the next-cheapest **minimal** repair, so the list comes out in cost order and every item is
proven. Random restarts can return the same repair twice or skip a cheaper one. Verified against brute
force on 200 tiny instances. Example: on hard_n25_d3_s1 the five best repairs cost 49, 50, 50, 50, 51,
and the solver examined 9 candidates out of about 10^27 (`results/k_best_alternatives.csv`).

### 5.2 Branching as a representation of a cut time travel

**Choice.** When a repair cuts a time-travel link, the arrival does not vanish. It starts a branch timeline,
and we check that the main timeline plus all branches contain no loop.

**Why.** It matches the "multiverse" reading of time travel and makes the repaired story easy to explain.
We state clearly that branching is a way to show a repair, not an extra optimization operation
(`docs/limitations.md`).

---

## 6. Input format and tools

### 6.1 Our own `.timeline` notation

**Choice.** A small text format: `@1900 E1 | place | people`, `A => B`, `A ~> B`, `A !! B`, `price ...`.

**Why.** JSON is fine for programs but hard to write by hand. The text format fits a whole scenario in a
few lines, it can be typed in the viewer, and errors point to the exact line number. JSON is still
accepted, so nothing is lost.

### 6.2 Command-line tool

**Choice.** `timeline-repair FILE --loops ... --top K --time-limit S --save-report FILE`.

**Why.** Anyone can check a timeline without opening the notebook. Large loop-only timelines are routed
to ILP v3, and the tool prints the UB/LB/gap certificate.

### 6.3 Interactive viewer that runs in the browser

**Choice.** A static web page (GitHub Pages) with three tabs: explore scenarios, see the certificate of
every benchmark, and write your own timeline.

**Why.**
- No server and no installation: the professor opens a link.
- The scenario and certificate data are **generated** from the solver and from `results/*.csv`
  by `python -m timeline_repair.viewer_build`. Nothing is typed by hand.
- The browser engine (`docs/viewer/engine.js`) is a second implementation, and `tests/test_viewer_engine.py`
  checks that it gives the same paradox counts and the same best price as Python on every scenario and on
  150 random timelines. Two independent implementations that agree are strong evidence that both are right.
- If the in-browser search hits its node limit, the page says so instead of claiming optimality.

---

## 7. Verification and reproducibility

### 7.1 Every exact claim is checked by an independent method

| Claim | Independent check |
|---|---|
| ILP repair is optimal | exhaustive search on small instances (`results/independent_optimality_verification.csv`) |
| unified repair over all kinds is optimal | brute force on 200 random timelines, both loop policies |
| k best repairs are the true k best | brute-force enumeration of minimal repairs on 200 tiny instances |
| strict ILP is optimal | exhaustive search over the earliest-years decisions |
| browser engine is correct | same answers as the Python engine |

### 7.2 Reproducible Kaggle run and continuous integration

**Choice.** Fixed seeds, checkpoints after every section, a final cell that checks that every checkpoint
exists and writes `environment.json` with versions, and 29 automated tests on GitHub Actions.

**Why.** A result that cannot be re-run is not a result. A reviewer can press "Run All" on Kaggle or look
at the green test badge on GitHub.

---

## 8. What we chose not to claim

- We do not claim the 500-event repair is optimal. We claim it is within 10.5% of optimal, and we prove it.
- Results with a time limit can differ slightly between runs (machine speed). The bounds are always valid.
- The data is synthetic. F1 = 1.0 means the detector finds the modelled kinds, not every possible paradox.

Being precise about the limits is part of the result. See [limitations.md](limitations.md).
