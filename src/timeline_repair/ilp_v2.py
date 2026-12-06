"""ILP v2: SCC decomposition, LP cutting planes with exact separation, redundancy removal."""
from .model import _rows_to_matrix, build_cycle_repair_model, cycle_row, find_short_cycles, greedy_completion, residual_graph
import time
import math
import tracemalloc
import numpy as np
import networkx as nx
from scipy.optimize import milp, linprog, LinearConstraint, Bounds


def separate_fractional_cycles(nodes, deps, index, values, max_cuts=200, eps=1e-6):
    """Exact separation: return cycles whose weight sum(x_v) + sum(y_e) < 1.

    Node splitting: event v becomes (v,'in') -> (v,'out') with weight x_v,
    dependency u->v becomes (u,'out') -> (v,'in') with weight y_e.
    For every event s, the shortest path (s,'out') -> (s,'in') plus x_s is the
    lightest cycle through s, so no violated cycle can be missed.
    """
    h = nx.DiGraph()
    for v in nodes:
        h.add_edge((v, "in"), (v, "out"), weight=max(0.0, values[index[("remove_event", v)]]))
    for d in deps:
        u, v = d["source"], d["target"]
        h.add_edge((u, "out"), (v, "in"),
                   weight=max(0.0, values[index[("disable_dependency", (u, v))]]))
    cycles, seen = [], set()
    for s in nodes:
        x_s = max(0.0, values[index[("remove_event", s)]])
        if x_s >= 1 - eps:
            continue
        try:
            dist, path = nx.single_source_dijkstra(h, (s, "out"), target=(s, "in"), cutoff=1 - eps - x_s)
        except nx.NetworkXNoPath:
            continue
        if dist + x_s < 1 - eps:
            cyc = [s] + [p[0] for p in path[1:] if p[1] == "in" and p[0] != s]
            key = frozenset(cyc)
            if key not in seen:
                seen.add(key)
                cycles.append(cyc)
                if len(cycles) >= max_cuts:
                    break
    return cycles


def remove_redundant_repairs(events, deps, variables, index, chosen):
    """Undo repairs that are not needed (most expensive first). Keeps the graph acyclic."""
    chosen = set(chosen)
    for key in sorted(chosen, key=lambda k: -variables[index[k]][2]):
        trial = chosen - {key}
        if nx.is_directed_acyclic_graph(residual_graph(events, deps, trial)):
            chosen = trial
    return chosen


def _solve_component(events, deps, variables, index, deadline, stats):
    """Exact lazy-cut ILP for ONE strongly connected component. Returns (UB, LB, repair set)."""
    comp_nodes = [e["id"] for e in events]
    keys = [("remove_event", v) for v in comp_nodes] + \
           [("disable_dependency", (d["source"], d["target"])) for d in deps]
    local = {k: j for j, k in enumerate(keys)}               # component column numbering
    n = len(keys)
    cost = np.array([variables[index[k]][2] for k in keys])
    upper = np.array([1.0 if variables[index[k]][3] else 0.0 for k in keys])

    rows, seen = [], set()
    def add_cycles(cycles):
        added = 0
        for cyc in cycles:
            cols = tuple(sorted(cycle_row(cyc, local)))
            if cols not in seen:
                seen.add(cols); rows.append(cols); added += 1
        return added

    add_cycles(find_short_cycles(residual_graph(events, deps, set()), per_component=50))

    # ---- Phase A: LP cutting planes (strong, valid lower bound) ----
    lp_lb = 0.0
    while time.perf_counter() < deadline:
        res = linprog(cost, A_ub=-_rows_to_matrix(rows, n), b_ub=-np.ones(len(rows)),
                      bounds=list(zip(np.zeros(n), upper)), method="highs")
        if res.status != 0:
            break
        lp_lb = max(lp_lb, float(res.fun))   # LP over a subset of cycles: always a valid LB
        stats["lp_rounds"] += 1
        new = separate_fractional_cycles(comp_nodes, deps, local, res.x)
        if not new or add_cycles(new) == 0:
            break                              # LP relaxation of the full model reached

    # ---- Phase B: integer rounds with lazy cycle constraints ----
    best_ub, best_set, lb = math.inf, None, lp_lb
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            break
        res = milp(cost, constraints=[LinearConstraint(_rows_to_matrix(rows, n), lb=1, ub=np.inf)],
                   integrality=np.ones(n), bounds=Bounds(np.zeros(n), upper),
                   options={"time_limit": remaining, "disp": False})
        stats["ilp_rounds"] += 1
        bound = res.fun if res.status == 0 else getattr(res, "mip_dual_bound", None)
        if bound is not None and np.isfinite(bound):
            lb = max(lb, float(bound))
        if res.x is None:
            break
        chosen = {keys[j] for j in range(n) if res.x[j] > 0.5}
        completed = greedy_completion(events, deps, variables, index, chosen)
        if completed is not None:
            completed = remove_redundant_repairs(events, deps, variables, index, completed)
            ub = sum(variables[index[k]][2] for k in completed)
            if ub < best_ub - 1e-9:
                best_ub, best_set = ub, completed
        if best_ub - lb <= 1e-6 * max(1.0, best_ub):
            break                                  # UB = LB: component solved
        if res.status != 0:
            break                                  # time limit inside HiGHS
        new = find_short_cycles(residual_graph(events, deps, chosen), per_component=30)
        if not new:
            best_ub, best_set, lb = float(res.fun), chosen, float(res.fun)
            break                                  # relaxed optimum is acyclic: optimal
        add_cycles(new)
    stats["cycle_constraints"] += len(rows)
    if best_set is None:                           # no time at all: fall back to greedy
        best_set = greedy_completion(events, deps, variables, index, set())
        best_ub = sum(variables[index[k]][2] for k in best_set)
    return best_ub, min(lb, best_ub), best_set


def ilp_cycle_repair_v2(data, time_limit=60.0):
    """Exact solver v2: SCC decomposition + LP cutting planes + lazy-cut ILP."""
    tracemalloc.start()
    t0 = time.perf_counter()
    events, deps, variables, index = build_cycle_repair_model(data)
    g = residual_graph(events, deps, set())
    sccs = [c for c in nx.strongly_connected_components(g)
            if len(c) > 1 or any(g.has_edge(v, v) for v in c)]
    sccs.sort(key=len)                              # small components first

    stats = {"lp_rounds": 0, "ilp_rounds": 0, "cycle_constraints": 0}
    total_ub, total_lb, repair = 0.0, 0.0, set()
    total_size = sum(len(c) for c in sccs) or 1
    for i, comp in enumerate(sccs):
        # time budget proportional to component size, unused time rolls over
        left = time_limit - (time.perf_counter() - t0)
        share = left * len(comp) / max(1, sum(len(c) for c in sccs[i:]))
        comp_events = [e for e in events if e["id"] in comp]
        comp_deps = [d for d in deps if d["source"] in comp and d["target"] in comp]
        ub, lb, chosen = _solve_component(comp_events, comp_deps, variables, index,
                                          time.perf_counter() + share, stats)
        total_ub += ub; total_lb += lb; repair |= chosen

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    proven = total_ub - total_lb <= 1e-6 * max(1.0, total_ub)
    if proven:
        total_lb = total_ub
    gap = 0.0 if total_ub <= 1e-12 else (total_ub - total_lb) / total_ub * 100
    feasible = nx.is_directed_acyclic_graph(residual_graph(events, deps, repair))  # independent check
    return {
        "UB": total_ub, "LB": total_lb, "gap_percent": gap,
        "optimality_proven": proven, "feasible": feasible,
        "changes": sorted(repair, key=str),
        "cyclic_components": len(sccs),
        "largest_component": max((len(c) for c in sccs), default=0),
        "lp_rounds": stats["lp_rounds"], "ilp_rounds": stats["ilp_rounds"],
        "cycle_constraints": stats["cycle_constraints"],
        "time_s": elapsed, "peak_memory_kib": peak / 1024,
    }
