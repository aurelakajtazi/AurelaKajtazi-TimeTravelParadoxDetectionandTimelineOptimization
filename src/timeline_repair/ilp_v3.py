"""ILP v3 (main solver): dominance reductions, integer bounds, cutoff, LP-guided and local-search upper bounds."""
from .model import _rows_to_matrix, build_cycle_repair_model, cycle_row, find_short_cycles, residual_graph
# Professor's question: "How far is our solution from the optimum?"
# ILP v3 answers it more tightly and SHOWS the answer evolving over time.
#
# New, each one keeps the solver exact:
#
# 1) Dominance reductions (fewer variables, smaller search space).
#    Rule A: dependency e = (u, v). Every cycle through e also passes through u
#            and through v. If removing u (or v) costs <= disabling e, then any
#            repair that disables e can remove that event instead, for no more
#            cost and hitting at least the same cycles. So y_e = 0 is safe.
#    Rule B: event v with exactly ONE incoming (or ONE outgoing) dependency e
#            inside its component. Then the cycles through v are exactly the
#            cycles through e. If disabling e is strictly cheaper, x_v = 0 is safe.
#    (Rule A replaces an edge by a node, Rule B a node by a cheaper edge; costs
#     strictly decrease along any chain of replacements, so applying both is safe.)
#
# 2) Integer rounding. All costs in our data are integers, so any repair costs
#    an integer and LB can be rounded up: LB = ceil(LB - 1e-6).
#
# 3) Objective cutoff. Once a repair of cost UB is known, every later ILP round
#    only searches for repairs of cost <= UB - 1. If none exists, UB is optimal.
#
# 4) Bound tracking. Every improvement of LB or UB is recorded with its time,
#    so we can plot the certified gap over time.
#
# 5) Search-effort metrics: candidate timelines (integer solutions) examined,
#    HiGHS branch-and-bound nodes, and the share of variables removed by rule A/B.

import time
import math
import tracemalloc
import numpy as np
import networkx as nx
from scipy.optimize import milp, linprog, LinearConstraint, Bounds
from scipy.sparse import csr_matrix as _csr
from scipy.sparse.csgraph import dijkstra as _cs_dijkstra


def separate_fractional_cycles_fast(nodes, deps, index, values, max_cuts=300, eps=1e-6):
    """Same exact separation as Step 3 (node splitting + shortest paths), but all
    shortest paths are computed at once by SciPy's compiled Dijkstra."""
    n = len(nodes)
    pos = {v: i for i, v in enumerate(nodes)}
    tiny = 1e-9                        # sparse matrices drop exact zeros, so add a tiny weight
    src, dst, w = [], [], []
    for v in nodes:                    # in-copy i -> out-copy n+i, weight x_v
        src.append(pos[v]); dst.append(n + pos[v])
        w.append(max(0.0, values[index[("remove_event", v)]]) + tiny)
    for d in deps:                     # out-copy of u -> in-copy of v, weight y_e
        src.append(n + pos[d["source"]]); dst.append(pos[d["target"]])
        w.append(max(0.0, values[index[("disable_dependency", (d["source"], d["target"]))]]) + tiny)
    graph = _csr((w, (src, dst)), shape=(2 * n, 2 * n))
    starts = [n + i for i in range(n)]
    dist, pred = _cs_dijkstra(graph, directed=True, indices=starts, return_predecessors=True, limit=1.0)
    cycles, seen = [], set()
    x = np.array([max(0.0, values[index[("remove_event", v)]]) for v in nodes])
    total = np.array([dist[i, i] for i in range(n)]) + x          # lightest cycle through each event
    for i in np.argsort(total):                                   # lightest cycles first
        if not np.isfinite(total[i]) or total[i] >= 1 - eps:
            break
        path, cur = [], i                                         # walk back from the in-copy of s
        while cur >= 0 and cur != starts[i]:
            if cur < n:
                path.append(nodes[cur])
            cur = pred[i, cur]
        if cur != starts[i]:
            continue                                              # (should not happen)
        cyc = [nodes[i]] + [v for v in reversed(path) if v != nodes[i]]
        key = frozenset(cyc)
        if key not in seen:
            seen.add(key); cycles.append(cyc)
            if len(cycles) >= max_cuts:
                break
    return cycles


def greedy_completion_fast(events, deps, variables, index, chosen):
    """Same rule as greedy_completion, but updates ONE graph instead of rebuilding it."""
    chosen = set(chosen)
    g = residual_graph(events, deps, chosen)
    while True:
        try:
            cycle_edges = nx.find_cycle(g)
        except nx.NetworkXNoCycle:
            return chosen
        options = []
        for u, v in cycle_edges:
            for key in (("remove_event", u), ("disable_dependency", (u, v))):
                _, _, c, allowed = variables[index[key]]
                if allowed:
                    options.append((c, str(key), key))
        if not options:
            return None
        key = min(options)[2]
        chosen.add(key)
        if key[0] == "remove_event":
            g.remove_node(key[1])
        else:
            g.remove_edge(*key[1])


def remove_redundant_repairs_fast(events, deps, variables, index, chosen):
    """Same result type as remove_redundant_repairs: put back unneeded repairs,
    checking only whether the put-back item closes a cycle (a reachability test)."""
    chosen = set(chosen)
    g = residual_graph(events, deps, chosen)
    out_edges, in_edges = {}, {}
    for d in deps:
        out_edges.setdefault(d["source"], []).append(d["target"])
        in_edges.setdefault(d["target"], []).append(d["source"])
    for key in sorted(chosen, key=lambda k: -variables[index[k]][2]):
        if key[0] == "disable_dependency":
            u, v = key[1]
            if u in g and v in g and not nx.has_path(g, v, u):
                g.add_edge(u, v); chosen.discard(key)
        else:
            v = key[1]
            succ = [w for w in out_edges.get(v, []) if w in g and ("disable_dependency", (v, w)) not in chosen]
            pred = [w for w in in_edges.get(v, []) if w in g and ("disable_dependency", (w, v)) not in chosen]
            g.add_node(v)
            g.add_edges_from((v, w) for w in succ)
            g.add_edges_from((w, v) for w in pred)
            if any(nx.has_path(g, w, v) for w in succ) or (v in succ):
                g.remove_node(v)
            else:
                chosen.discard(key)
    return chosen


def lp_guided_completion(events, deps, variables, index, values_by_key):
    """Primal heuristic: start from the items the (LP or ILP) solution chose (value >= 0.5),
    then break each leftover cycle with the item the solution "liked" most:
    smallest cost * (1 - value). Ends with redundancy removal. Always feasible or None."""
    chosen = {k for k, val in values_by_key.items() if val >= 0.5 and variables[index[k]][3]}
    g = residual_graph(events, deps, chosen)
    while True:
        try:
            cycle_edges = nx.find_cycle(g)
        except nx.NetworkXNoCycle:
            break
        options = []
        for u, v in cycle_edges:
            for key in (("remove_event", u), ("disable_dependency", (u, v))):
                _, _, c, allowed = variables[index[key]]
                if allowed:
                    options.append((c * (1.0 - min(1.0, values_by_key.get(key, 0.0))) + 1e-6 * c, str(key), key))
        if not options:
            return None
        key = min(options)[2]
        chosen.add(key)
        if key[0] == "remove_event":
            g.remove_node(key[1])
        else:
            g.remove_edge(*key[1])
    return remove_redundant_repairs_fast(events, deps, variables, index, chosen)


def local_search_improve(events, deps, variables, index, best_set, values_by_key, deadline):
    """Primal heuristic (1-swap local search): drop one chosen repair, forbid it,
    repair the cycles that reopen as cheaply as possible (guided by the LP values)
    and keep the new set if it is cheaper. Any result is a valid repair (an UB)."""
    def cost_of(sel):
        return sum(variables[index[k]][2] for k in sel)
    best, best_cost = set(best_set), cost_of(best_set)
    improved = True
    while improved and time.perf_counter() < deadline:
        improved = False
        for drop in sorted(best, key=lambda k: -variables[index[k]][2]):
            if time.perf_counter() >= deadline:
                break
            chosen = best - {drop}
            g = residual_graph(events, deps, chosen)
            ok = True
            while True:
                try:
                    cycle_edges = nx.find_cycle(g)
                except nx.NetworkXNoCycle:
                    break
                options = []
                for u, v in cycle_edges:
                    for key in (("remove_event", u), ("disable_dependency", (u, v))):
                        _, _, c, allowed = variables[index[key]]
                        if allowed and key != drop:
                            w = c * (1.0 - min(1.0, values_by_key.get(key, 0.0))) + 1e-6 * c
                            options.append((w, str(key), key))
                if not options:
                    ok = False
                    break
                key = min(options)[2]
                chosen.add(key)
                if key[0] == "remove_event":
                    g.remove_node(key[1])
                else:
                    g.remove_edge(*key[1])
            if not ok:
                continue
            chosen = remove_redundant_repairs_fast(events, deps, variables, index, chosen)
            c = cost_of(chosen)
            if c < best_cost - 1e-9:
                best, best_cost, improved = chosen, c, True
                break
    return best, best_cost


V3_ROUND_TIME_FRACTION = 0.15


V3_ROUND_GROWTH = 1.5


V3_LOCAL_SEARCH_SECONDS = 3.0


V3_LOCAL_SEARCH_SHARE = 0.10


V3_USE_CUTOFF = True


def dominance_fixings(events, deps, variables, index):
    """Return the set of variable keys that can safely be fixed to 0 (rules A and B)."""
    fixed = set()
    cost = lambda key: variables[index[key]][2]
    allowed = lambda key: variables[index[key]][3]
    # Rule A: a dependency dominated by one of its endpoint events
    for d in deps:
        e = ("disable_dependency", (d["source"], d["target"]))
        if not allowed(e):
            continue
        for endpoint in (d["source"], d["target"]):
            node = ("remove_event", endpoint)
            if allowed(node) and cost(node) <= cost(e):
                fixed.add(e)
                break
    # Rule B: an event with a single incoming or outgoing dependency that is cheaper
    ins, outs = {}, {}
    for d in deps:
        outs.setdefault(d["source"], []).append(d)
        ins.setdefault(d["target"], []).append(d)
    for ev in events:
        v = ev["id"]
        node = ("remove_event", v)
        if not allowed(node):
            continue
        for lst in (ins.get(v, []), outs.get(v, [])):
            if len(lst) == 1:
                e = ("disable_dependency", (lst[0]["source"], lst[0]["target"]))
                if allowed(e) and cost(e) < cost(node):
                    fixed.add(node)
                    break
    return fixed


def _all_integer_costs(variables):
    return all(abs(c - round(c)) < 1e-9 for _, _, c, allowed in variables if allowed)


def _solve_component_v3(events, deps, variables, index, deadline, stats, report, integer_costs):
    """Exact lazy-cut ILP for one strongly connected component, with reductions,
    integer rounding, objective cutoff and bound reporting. Returns (UB, LB, repair)."""
    keys = [("remove_event", e["id"]) for e in events] + \
           [("disable_dependency", (d["source"], d["target"])) for d in deps]
    local = {k: j for j, k in enumerate(keys)}
    n = len(keys)
    fixed = dominance_fixings(events, deps, variables, index)
    stats["variables"] += n
    stats["fixed_by_dominance"] += len(fixed)
    cost = np.array([variables[index[k]][2] for k in keys])
    upper = np.array([0.0 if (k in fixed or not variables[index[k]][3]) else 1.0 for k in keys])
    round_up = (lambda x: math.ceil(x - 1e-6)) if integer_costs else (lambda x: x)

    rows, seen = [], set()
    def add_cycles(cycles):
        added = 0
        for cyc in cycles:
            cols = tuple(sorted(cycle_row(cyc, local)))
            if cols not in seen:
                seen.add(cols); rows.append(cols); added += 1
        return added

    comp_nodes = [e["id"] for e in events]
    add_cycles(find_short_cycles(residual_graph(events, deps, set()), per_component=50))

    best_ub, best_set, lb = math.inf, None, 0.0
    # quick first upper bound: greedy completion of "nothing chosen"
    first = greedy_completion_fast(events, deps, variables, index, set())
    if first is not None:
        first = remove_redundant_repairs_fast(events, deps, variables, index, first)
        best_ub, best_set = sum(variables[index[k]][2] for k in first), first
        report(lb, best_ub)

    # Phase A: LP cutting planes (valid LB from the first round on)
    last_lp = {}
    while time.perf_counter() < deadline:
        res = linprog(cost, A_ub=-_rows_to_matrix(rows, n), b_ub=-np.ones(len(rows)),
                      bounds=list(zip(np.zeros(n), upper)), method="highs")
        if res.status != 0:
            break
        stats["lp_rounds"] += 1
        lb = max(lb, round_up(float(res.fun)))
        last_lp = {keys[j]: res.x[j] for j in range(n)}
        guided = lp_guided_completion(events, deps, variables, index,
                                      {keys[j]: res.x[j] for j in range(n)})
        if guided is not None:
            ub = sum(variables[index[k]][2] for k in guided)
            if ub < best_ub - 1e-9:
                best_ub, best_set = ub, guided
        report(lb, best_ub)
        new = separate_fractional_cycles_fast(comp_nodes, deps, local, res.x)
        if not new or add_cycles(new) == 0:
            break

    # local search on the LP-guided incumbent before the integer rounds
    if best_set is not None and best_ub - lb > 1e-6:
        ls_deadline = min(deadline, time.perf_counter()
                          + V3_LOCAL_SEARCH_SHARE * max(0.0, deadline - time.perf_counter()))
        improved_set, improved_ub = local_search_improve(
            events, deps, variables, index, best_set, last_lp, ls_deadline)
        if improved_ub < best_ub - 1e-9:
            best_ub, best_set = improved_ub, improved_set
        report(lb, best_ub)

    # Phase B: integer rounds with lazy cycles and an objective cutoff
    phase_b_budget = max(1.0, deadline - time.perf_counter())
    round_cap = max(5.0, V3_ROUND_TIME_FRACTION * phase_b_budget)
    while best_ub - lb > 1e-6:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            break
        round_limit = min(remaining, round_cap)
        A = _rows_to_matrix(rows, n)
        constraints = [LinearConstraint(A, lb=1, ub=np.inf)]
        cutoff = best_ub - (1.0 if integer_costs else 1e-6)
        if V3_USE_CUTOFF and math.isfinite(best_ub):
            constraints.append(LinearConstraint(cost.reshape(1, -1), lb=-np.inf, ub=cutoff))
        res = milp(cost, constraints=constraints, integrality=np.ones(n),
                   bounds=Bounds(np.zeros(n), upper),
                   options={"time_limit": round_limit, "disp": False})
        stats["ilp_rounds"] += 1
        stats["bnb_nodes"] += int(getattr(res, "mip_node_count", 0) or 0)
        if res.status == 2 and V3_USE_CUTOFF:     # no repair cheaper than UB exists
            lb = best_ub
            report(lb, best_ub)
            break
        bound = res.fun if res.status == 0 else getattr(res, "mip_dual_bound", None)
        if bound is not None and np.isfinite(bound):
            # true optimum is either the incumbent UB or a repair of cost <= cutoff
            lb = max(lb, min(best_ub, round_up(float(bound))) if V3_USE_CUTOFF else round_up(float(bound)))
        if res.x is None:
            report(lb, best_ub)
            break
        stats["candidates"] += 1
        chosen = {keys[j] for j in range(n) if res.x[j] > 0.5}
        completed = lp_guided_completion(events, deps, variables, index,
                                         {keys[j]: res.x[j] for j in range(n)})
        if completed is not None:
            ub = sum(variables[index[k]][2] for k in completed)
            if ub < best_ub - 1e-9:
                best_ub, best_set = ub, completed
        if best_set is not None and res.status != 0:
            ls_deadline = min(deadline, time.perf_counter() + V3_LOCAL_SEARCH_SECONDS)
            improved_set, improved_ub = local_search_improve(
                events, deps, variables, index, best_set,
                {keys[j]: res.x[j] for j in range(n)}, ls_deadline)
            if improved_ub < best_ub - 1e-9:
                best_ub, best_set = improved_ub, improved_set
                stats["candidates"] += 1
        report(lb, best_ub)
        if res.status != 0:
            # this round hit its time cap: add the cycles its solution still contains
            # (the next round then sees a tighter relaxation) and continue
            # later rounds get longer (V3_ROUND_GROWTH) so the lower bound can also grow
            new = find_short_cycles(residual_graph(events, deps, chosen), per_component=30)
            added = add_cycles(new) if new else 0
            round_cap *= V3_ROUND_GROWTH if added else 2 * V3_ROUND_GROWTH
            continue
        new = find_short_cycles(residual_graph(events, deps, chosen), per_component=30)
        if not new:                                # this round's optimum is acyclic
            val = float(res.fun)
            if val < best_ub - 1e-9:
                best_ub, best_set = val, chosen
            lb = best_ub
            report(lb, best_ub)
            break
        add_cycles(new)

    stats["cycle_constraints"] += len(rows)
    return best_ub, min(lb, best_ub), best_set


def ilp_cycle_repair_v3(data, time_limit=60.0):
    """Exact solver v3 with bound history. Same output fields as v2, plus history and metrics."""
    tracemalloc.start()
    t0 = time.perf_counter()
    events, deps, variables, index = build_cycle_repair_model(data)
    integer_costs = _all_integer_costs(variables)
    g = residual_graph(events, deps, set())
    sccs = sorted([c for c in nx.strongly_connected_components(g)
                   if len(c) > 1 or any(g.has_edge(v, v) for v in c)], key=len)

    stats = {"lp_rounds": 0, "ilp_rounds": 0, "cycle_constraints": 0, "candidates": 0,
             "bnb_nodes": 0, "variables": 0, "fixed_by_dominance": 0}
    comp_lb = [0.0] * len(sccs)
    comp_ub = [math.inf] * len(sccs)
    history = []

    def make_reporter(i):
        def report(lb, ub):
            comp_lb[i], comp_ub[i] = lb, ub
            # components not reached yet: LB 0, UB unknown
            total_lb = sum(comp_lb)
            total_ub = sum(comp_ub) if all(math.isfinite(u) for u in comp_ub) else math.inf
            history.append((time.perf_counter() - t0, total_lb, total_ub))
        return report

    # first global upper bound: greedy on everything, so the gap exists from second 0
    for i, comp in enumerate(sccs):
        ce = [e for e in events if e["id"] in comp]
        cd = [d for d in deps if d["source"] in comp and d["target"] in comp]
        first = greedy_completion_fast(ce, cd, variables, index, set())
        if first is not None:
            comp_ub[i] = sum(variables[index[k]][2] for k in first)
    if sccs:
        make_reporter(0)(0.0, comp_ub[0])

    repair = set()
    for i, comp in enumerate(sccs):
        left = time_limit - (time.perf_counter() - t0)
        share = left * len(comp) / max(1, sum(len(c) for c in sccs[i:]))
        ce = [e for e in events if e["id"] in comp]
        cd = [d for d in deps if d["source"] in comp and d["target"] in comp]
        ub, lb, chosen = _solve_component_v3(ce, cd, variables, index, time.perf_counter() + share,
                                             stats, make_reporter(i), integer_costs)
        comp_ub[i], comp_lb[i] = ub, lb
        repair |= chosen

    total_ub, total_lb = sum(comp_ub), sum(comp_lb)
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    proven = total_ub - total_lb <= 1e-6 * max(1.0, total_ub)
    if proven:
        total_lb = total_ub
    history.append((elapsed, total_lb, total_ub))
    gap = 0.0 if total_ub <= 1e-12 else (total_ub - total_lb) / total_ub * 100
    feasible = nx.is_directed_acyclic_graph(residual_graph(events, deps, repair))   # independent check
    n_vars = len(variables)
    return {
        "UB": total_ub, "LB": total_lb, "gap_percent": gap, "optimality_proven": proven,
        "feasible": feasible, "changes": sorted(repair, key=str),
        "cyclic_components": len(sccs), "largest_component": max((len(c) for c in sccs), default=0),
        "lp_rounds": stats["lp_rounds"], "ilp_rounds": stats["ilp_rounds"],
        "cycle_constraints": stats["cycle_constraints"],
        "candidate_timelines_examined": stats["candidates"] + 1,     # +1 for the greedy start
        "highs_bnb_nodes": stats["bnb_nodes"],
        "variables_total": n_vars,
        "variables_outside_cycles": n_vars - stats["variables"],
        "variables_fixed_by_dominance": stats["fixed_by_dominance"],
        "search_space_reduction_percent": 100 * (n_vars - stats["variables"] + stats["fixed_by_dominance"]) / max(1, n_vars),
        "integer_rounding": integer_costs,
        "history": history, "time_s": elapsed, "peak_memory_kib": peak / 1024,
    }
