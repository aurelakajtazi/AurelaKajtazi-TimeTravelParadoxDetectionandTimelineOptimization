# Mathematical model, algorithms and optimality bounds

## 1. Timeline as a graph

A timeline is a directed graph G = (V, E). Each event v ∈ V has a year t_v and repair costs.
Each dependency (u, v) ∈ E says "u causes v". It is either *causal* or *time-travel causal*.
A time-travel dependency may point back in time.

## 2. What counts as a paradox

| Paradox | Definition | Detection | Time |
|---|---|---|---|
| Causal loop | a directed cycle of active dependencies | strongly connected components (iterative Tarjan) | O(n + m) |
| Chronology violation | an ordinary causal dependency (u, v) with t_u > t_v | one pass over the dependencies | O(m) |
| Logical contradiction | a rule "p excludes q" with both p and q active | one check per rule, plus the causal chain | O(r (n + m)) |

A time travel into the past is **not** a paradox by itself. It is one only when it closes a loop (dataset 02 vs 03).

**Responsible dependency.** Inside a causal loop C, the years cannot strictly increase all the way
around, because sum over (u,v) in C of (t_v − t_u) = 0. So at least one dependency in C has t_v ≤ t_u.
That dependency points back in time, and we report it as responsible. When there are several, we report
the one with the largest jump back. In every dataset it is the time-travel dependency.

## 3. Cycle-repair model (minimum-cost feedback vertex/arc set)

    x_v = 1  if event v is removed        (cost c_v, only if removable)
    y_e = 1  if dependency e is disabled  (cost c_e, only if can_disable)

    minimize   Σ_v c_v x_v + Σ_e c_e y_e
    subject to Σ_{v∈C} x_v + Σ_{e∈C} y_e ≥ 1    for every directed cycle C
               x, y ∈ {0, 1}

The problem is NP-hard. There can be exponentially many cycles, so we add the constraints **lazily**:

1. Solve the problem with the cycles found so far. This is a *relaxation*, so its optimum is a **lower bound (LB)**.
2. Remove the chosen events and dependencies. If the rest has no cycle, the relaxed optimum is feasible for the
   full problem, so UB = LB and the result is **proven optimal**.
3. Otherwise, add the cycles that remain and repeat.

### ILP v3 (main solver), in short

- **SCC decomposition:** OPT = Σ OPT(component). Events outside cycles are fixed to 0.
- **LP cutting planes with exact separation:** each event is split into an in-copy and an out-copy, and
  shortest paths (SciPy Dijkstra) find every cycle whose LP weight is < 1. The LP value is a valid LB from the first round.
- **Dominance reductions** (exact):
  - Rule A: y_e = 0 if removing an endpoint costs ≤ c_e.
  - Rule B: x_v = 0 if v has a single in- or out-dependency e with c_e < c_v.
- **Integer bounds:** with integer costs, LB = ⌈LP⌉, and an objective cutoff ≤ UB − 1 is used.
- **Upper bounds (feasible repairs):** greedy completion, then LP-guided rounding after every LP round, then
  1-swap local search. Every UB is checked to be acyclic.
- **Time-capped integer rounds** that get longer each round, so both UB and LB can improve within the time limit.

### Certified gap

    gap = (UB − LB) / UB

UB is the cost of a repair we actually found. LB is a proven bound, so **no repair can cost less than LB**.
The true optimum always lies in [LB, UB]. This answers "how far are we from the optimum?" even when the
time limit stops the search: the distance is at most the gap.

## 4. Strict model (all repair operations)

| Decision | Meaning | Cost |
|---|---|---|
| r_v | remove event v (only if removable) | remove_cost |
| y_e | disable dependency e (only if allowed and not required) | disable_cost |
| s_v, t'_v ≥ t_v | delay event v to year t'_v | delay_cost |
| m_v | modify event v (its exclusion rules no longer apply) | modify_cost |
| b_k | block time travel k (erases its arrival event) | block_cost |

An event happens iff it is not removed and not erased by a blocked time travel.

- **C0:** only permitted decisions. Delays only move events later. By default, blocking cannot erase a non-removable event.
- **C1:** the kept dependencies form an acyclic graph (lazy cycle constraints, as in section 3).
- **C2:** t'_u ≤ t'_v for every kept ordinary causal dependency (big-M constraint, switched off when u or v is erased or the dependency is disabled).
- **C3:** a required dependency (u, v) cannot be disabled, and v can only happen if u happens.
- **C4:** for every rule "p excludes q": a_p + a_q ≤ 1 + m_p.

**Earliest-years theorem.** Once the removed, disabled and blocked sets are fixed, C2 is a system of
difference constraints. Its smallest solution is t'_v = max(t_v, max over u→v of t'_u) for delayed events.
If any choice of years works, this one works too. So an exact search only decides *which* events are
delayed, not the years. The strict ILP is verified against exhaustive search, which enumerates exactly these decisions.

## 5. k best alternative timelines

After repair S is found, the no-good constraint Σ_{j∈S} x_j ≤ |S| − 1 excludes S and every superset of S.
The next ILP optimum is then the next-cheapest **minimal** repair. With positive costs, this lists the
minimal repairs in increasing cost order. Each one is proven, and its count is limited by the
`max alternative timelines` input. Verified against brute force on random instances.

**Branching.** When a repair disables a time-travel dependency u → v, the arrival is not deleted.
Copies of v and everything that follows from v form a new branch timeline. We check that the main
timeline plus all branches contain no loop.

## 6. Complexity summary

| Task | Time | Memory |
|---|---|---|
| Causal loops (iterative Tarjan) | O(n + m) | O(n) |
| Loop-free check (Kahn) | O(n + m) | O(n) |
| Chronology violations | O(m) | O(n) |
| Responsible dependency of every loop | O(m log m) | O(m) |
| Minimum-cost repair | NP-hard, exponential worst case | rows × variables |
| k best alternatives | k ILP solves | rows × variables |

Measured: detection time grows with exponent ≈ 1.0 from 1,000 to 1,000,000 events (Section 15 of the notebook).
