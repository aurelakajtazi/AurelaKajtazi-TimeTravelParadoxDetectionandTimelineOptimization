"""ILP v1: exact lazy cycle-constraint ILP (reference implementation)."""
from .model import build_cycle_repair_model, cycle_row, find_short_cycles, greedy_completion, residual_graph
import time
import math
import tracemalloc
import numpy as np
import networkx as nx
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix


def ilp_cycle_repair(data, time_limit=60.0, verbose=False):
    """Exact lazy-constraint ILP. Returns UB, LB, certified gap and search statistics."""
    tracemalloc.start()
    t0 = time.perf_counter()
    events, deps, variables, index = build_cycle_repair_model(data)
    n = len(variables)
    cost = np.array([c for _, _, c, _ in variables])
    upper = np.array([1.0 if allowed else 0.0 for *_, allowed in variables])  # forbidden ops fixed to 0

    rows = []
    seen = set()
    def add_cycles(cycles):
        added = 0
        for cyc in cycles:
            cols = tuple(sorted(cycle_row(cyc, index)))
            if cols not in seen:
                seen.add(cols)
                rows.append(cols)
                added += 1
        return added

    add_cycles(find_short_cycles(residual_graph(events, deps, set())))

    best_ub, best_set = math.inf, None
    lb = 0.0
    iterations, status = 0, "time_limit"
    history = []   # dynamic bound tracking: (iteration, seconds, LB, UB)

    while True:
        remaining = time_limit - (time.perf_counter() - t0)
        if remaining <= 0:
            break
        iterations += 1
        if rows:
            data_, ri, ci = [], [], []
            for r, cols in enumerate(rows):
                for c in cols:
                    ri.append(r); ci.append(c); data_.append(1.0)
            A = csr_matrix((data_, (ri, ci)), shape=(len(rows), n))
            constraints = [LinearConstraint(A, lb=np.ones(len(rows)), ub=np.inf)]
        else:
            constraints = []
        res = milp(cost, constraints=constraints, integrality=np.ones(n),
                   bounds=Bounds(np.zeros(n), upper),
                   options={"time_limit": remaining, "disp": False})

        # Lower bound from this relaxation (valid for the full model)
        relax_lb = getattr(res, "mip_dual_bound", None)
        if res.status == 0:
            relax_lb = res.fun
        if relax_lb is not None and np.isfinite(relax_lb):
            lb = max(lb, float(relax_lb))
        if res.x is None:
            status = "infeasible" if res.status == 2 else "time_limit"
            break

        chosen = {(variables[j][0], variables[j][1]) for j in range(n) if res.x[j] > 0.5}

        # Upper bound: greedily complete the relaxed solution into a feasible repair
        completed = greedy_completion(events, deps, variables, index, chosen)
        if completed is not None:
            ub = sum(variables[index[k]][2] for k in completed)
            if ub < best_ub - 1e-9:
                best_ub, best_set = ub, completed
        history.append((iterations, time.perf_counter() - t0, lb, best_ub))
        if verbose:
            print(f"iter {iterations:3d} | cuts {len(rows):5d} | LB {lb:9.3f} | UB {best_ub:9.3f}")

        new_cycles = find_short_cycles(residual_graph(events, deps, chosen))
        if not new_cycles and res.status == 0:
            status = "optimal"          # relaxed optimum is feasible => globally optimal
            break
        if res.status != 0:
            break                       # HiGHS stopped on the time limit
        add_cycles(new_cycles)

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    if best_ub < math.inf and best_ub - lb <= 1e-6 * max(1.0, abs(best_ub)):
        lb, status = best_ub, "optimal"
    gap = 0.0 if best_ub == 0 else ((best_ub - lb) / best_ub * 100 if best_ub < math.inf else None)

    # Independent feasibility check of the returned repair
    feasible = best_set is not None and nx.is_directed_acyclic_graph(residual_graph(events, deps, best_set))

    return {
        "UB": best_ub, "LB": lb, "gap_percent": gap,
        "optimality_proven": status == "optimal",
        "status": status, "feasible": feasible,
        "changes": sorted(best_set, key=str) if best_set else [],
        "iterations": iterations, "cycle_constraints": len(rows),
        "time_s": elapsed, "peak_memory_kib": peak / 1024,
        "history": history,
    }
