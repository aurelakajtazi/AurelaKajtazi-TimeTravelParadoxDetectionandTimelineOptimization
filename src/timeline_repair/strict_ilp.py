"""Exact ILP for the strict model."""
from .model import find_short_cycles
from . import strict_model as _strict_model
from .strict_model import _earliest_years, empty_solution, solution_cost, validate_solution
#
# Variables (all 0/1 except the years T_v):
#   r_v  remove event v          b_k  block time travel k
#   z_v  event v is erased       (z_v = 1  iff  r_v = 1 or some blocked k arrives at v)
#   y_e  disable dependency e    m_v  modify event v
#   s_v  delay event v           T_v  new year of v  (continuous)
#
# Linear constraints:
#   erased:     z_v >= r_v,  z_v >= b_k (k arrives at v),  z_v <= r_v + sum_k b_k
#   C1 cycles:  sum_{v in C} z_v + sum_{e in C} y_e >= 1      (added lazily)
#   C2 years:   T_u - T_v <= M (z_u + z_v + y_e)   for ordinary causal e=(u,v)
#               t_v <= T_v <= t_v + M s_v            (no delay => T_v = t_v)
#   C3 required (u,v):  z_u <= z_v                   (and y_uv fixed to 0)
#   C4 excludes (p,q):  z_p + z_q + m_p >= 1
#   M = (latest year - earliest year): no optimal repair needs a later year.
#
# relaxation (some cycles missing), so its value is a valid LOWER bound; when
# the kept graph of the round's solution is acyclic, that solution is feasible
# and optimal. Every returned repair is re-checked by validate_solution().

import time
import math
import tracemalloc
import numpy as np
import networkx as nx
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix


class _ModelBuilder:
    """Tiny helper that collects variables, bounds, costs and sparse constraint rows."""
    def __init__(self):
        self.names, self.lo, self.hi, self.cost, self.integer = [], [], [], [], []
        self.rows, self.rlo, self.rhi = [], [], []

    def var(self, name, lo=0.0, hi=1.0, cost=0.0, integer=True):
        self.names.append(name); self.lo.append(lo); self.hi.append(hi)
        self.cost.append(cost); self.integer.append(1 if integer else 0)
        return len(self.names) - 1

    def row(self, coeffs, lo=-np.inf, hi=np.inf):
        self.rows.append(coeffs); self.rlo.append(lo); self.rhi.append(hi)

    def solve(self, time_limit):
        n = len(self.names)
        ri, ci, vals = [], [], []
        for r, coeffs in enumerate(self.rows):
            for j, a in coeffs.items():
                ri.append(r); ci.append(j); vals.append(a)
        A = csr_matrix((vals, (ri, ci)), shape=(len(self.rows), n))
        cons = [LinearConstraint(A, np.array(self.rlo), np.array(self.rhi))] if self.rows else []
        return milp(np.array(self.cost), constraints=cons, integrality=np.array(self.integer),
                    bounds=Bounds(np.array(self.lo), np.array(self.hi)),
                    options={"time_limit": max(0.01, time_limit), "disp": False})


def _strict_heuristic_repair(data, sol):
    """Turn a round's (possibly cyclic) choice into a feasible repair.

    Leftover cycles are broken by the cheapest of: disabling a permitted
    dependency on the cycle, or removing an event on it together with every
    event that (transitively) requires it. Removing events never breaks C2 or C4.
    Returns a solution accepted by validate_solution, or None.
    """
    ev = {e["id"]: e for e in data["events"]}
    deps = [d for d in data["dependencies"] if d.get("active", True)]
    req_children = {}
    for d in deps:
        if d.get("required", False):
            req_children.setdefault(d["source"], set()).add(d["target"])
    sol = {k: (set(v) if not isinstance(v, dict) else dict(v)) for k, v in sol.items()}
    for _ in range(len(ev) + len(deps) + 1):
        ok, errors, _ = validate_solution(data, sol)
        if ok:
            return sol
        tts = {t["id"]: t for t in data.get("time_travel_operations", [])}
        erased = sol["remove_events"] | {tts[t]["arrive"] for t in sol["block_time_travel"]}
        active = {v for v in ev if v not in erased}
        kept = [d for d in deps if d["source"] in active and d["target"] in active
                and (d["source"], d["target"]) not in sol["disable_dependencies"]]
        g = nx.DiGraph([(d["source"], d["target"]) for d in kept])
        try:
            cycle = [u for u, _ in nx.find_cycle(g)]
        except (nx.NetworkXNoCycle, nx.NetworkXError):
            return None          # not a cycle problem: give up (the ILP handles it)
        options = []
        for i, u in enumerate(cycle):
            v = cycle[(i + 1) % len(cycle)]
            d = next(x for x in kept if x["source"] == u and x["target"] == v)
            if d.get("can_disable", False) and not d.get("required", False):
                options.append((float(d["disable_cost"]), "disable", (u, v)))
            closure, stack = {u}, [u]
            while stack:
                for w in req_children.get(stack.pop(), ()):
                    if w not in closure and w in active:
                        closure.add(w); stack.append(w)
            if all(ev[w].get("removable", True) for w in closure):
                options.append((sum(float(ev[w]["remove_cost"]) for w in closure), "remove", tuple(sorted(closure))))
        if not options:
            return None
        _, kind, target = min(options)
        if kind == "disable":
            sol["disable_dependencies"].add(target)
        else:
            sol["remove_events"] |= set(target)
            for w in target:
                sol["delay_events"].pop(w, None)
        # recompute the earliest years for the delayed events that remain
        erased = sol["remove_events"] | {tts[t]["arrive"] for t in sol["block_time_travel"]}
        active = {v for v in ev if v not in erased}
        kept = [d for d in deps if d["source"] in active and d["target"] in active
                and (d["source"], d["target"]) not in sol["disable_dependencies"]]
        years = _earliest_years(data, active, kept, set(sol["delay_events"]))
        if years is not None:
            sol["delay_events"] = {v: years[v] for v in sol["delay_events"]}
    return None


def strict_ilp_repair(data, time_limit=60.0):
    """Exact ILP for the full strict model, with UB / LB / certified gap."""
    tracemalloc.start()
    t0 = time.perf_counter()
    ev = {e["id"]: e for e in data["events"] if e.get("active", True)}
    deps = [d for d in data["dependencies"] if d.get("active", True)
            and d["source"] in ev and d["target"] in ev]
    tts = [t for t in data.get("time_travel_operations", []) if t.get("active", True)
           and t["arrive"] in ev and "block_cost" in t]
    years = [e["timestamp"] for e in ev.values()]
    M = float(max(years) - min(years)) if years else 0.0
    L = _ModelBuilder()

    r = {v: L.var(("r", v), hi=1.0 if e.get("removable", True) else 0.0, cost=float(e.get("remove_cost", 0.0)))
         for v, e in ev.items()}
    b = {}
    for t in tts:
        allowed = _strict_model.BLOCKING_MAY_ERASE_NON_REMOVABLE or ev[t["arrive"]].get("removable", True)
        b[t["id"]] = L.var(("b", t["id"]), hi=1.0 if allowed else 0.0, cost=float(t["block_cost"]))
    z = {v: L.var(("z", v)) for v in ev}
    y = {}
    for d in deps:
        e = (d["source"], d["target"])
        allowed = d.get("can_disable", False) and not d.get("required", False)
        y[e] = L.var(("y", e), hi=1.0 if allowed else 0.0, cost=float(d.get("disable_cost", 0.0)) if allowed else 0.0)
    triggers = {c["if_active"] for c in data.get("constraints", []) if c.get("type") == "excludes"}
    m = {v: L.var(("m", v), cost=float(ev[v]["modify_cost"])) for v in triggers if v in ev and "modify_cost" in ev[v]}
    s = {v: L.var(("s", v), cost=float(e["delay_cost"])) for v, e in ev.items() if "delay_cost" in e}
    T = {v: L.var(("T", v), lo=float(e["timestamp"]),
                  hi=float(e["timestamp"]) + (M if v in s else 0.0), integer=False) for v, e in ev.items()}

    # erased-event definition
    arrivals = {}
    for t in tts:
        arrivals.setdefault(t["arrive"], []).append(b[t["id"]])
    for v in ev:
        L.row({z[v]: 1, r[v]: -1}, lo=0)
        for bk in arrivals.get(v, []):
            L.row({z[v]: 1, bk: -1}, lo=0)
        L.row({z[v]: 1, r[v]: -1, **{bk: -1 for bk in arrivals.get(v, [])}}, hi=0)
    # C2 chronology (big-M) and delay link
    for v in s:
        L.row({T[v]: 1, s[v]: -M}, hi=float(ev[v]["timestamp"]))
    for d in deps:
        if d.get("kind", "causal") == "causal" and M > 0:
            u, v = d["source"], d["target"]
            L.row({T[u]: 1, T[v]: -1, z[u]: -M, z[v]: -M, y[(u, v)]: -M}, hi=0)
    # C3 required
    for d in deps:
        if d.get("required", False):
            L.row({z[d["source"]]: 1, z[d["target"]]: -1}, hi=0)
    # C4 excludes
    for c in data.get("constraints", []):
        if c.get("type") == "excludes" and c["if_active"] in ev and c["excludes"] in ev:
            p, q = c["if_active"], c["excludes"]
            coeffs = {z[p]: 1}
            coeffs[z[q]] = coeffs.get(z[q], 0) + 1
            if p in m:
                coeffs[m[p]] = 1
            L.row(coeffs, lo=1)

    def add_cycle(cycle):
        coeffs = {}
        for i, u in enumerate(cycle):
            v = cycle[(i + 1) % len(cycle)]
            coeffs[z[u]] = coeffs.get(z[u], 0) + 1
            coeffs[y[(u, v)]] = coeffs.get(y[(u, v)], 0) + 1
        key = tuple(sorted(coeffs.items()))
        if key in seen_cycles:
            return False
        seen_cycles.add(key)
        L.row(coeffs, lo=1)
        return True

    seen_cycles = set()
    full = nx.DiGraph([(d["source"], d["target"]) for d in deps])
    for cyc in find_short_cycles(full, per_component=50):
        add_cycle(cyc)

    best_ub, best_sol, lb, rounds, status = math.inf, None, 0.0, 0, "time_limit"
    while True:
        remaining = time_limit - (time.perf_counter() - t0)
        if remaining <= 0:
            break
        res = L.solve(remaining)
        rounds += 1
        bound = res.fun if res.status == 0 else getattr(res, "mip_dual_bound", None)
        if bound is not None and np.isfinite(bound):
            lb = max(lb, float(bound))
        if res.status == 2:
            status = "infeasible"; break
        if res.x is None:
            break
        x = res.x
        sol = empty_solution()
        sol["remove_events"] = {v for v in ev if x[r[v]] > 0.5}
        sol["block_time_travel"] = {k for k in b if x[b[k]] > 0.5}
        sol["disable_dependencies"] = {e for e in y if x[y[e]] > 0.5}
        sol["modify_events"] = {v for v in m if x[m[v]] > 0.5}
        erased = {v for v in ev if x[z[v]] > 0.5}
        delayed = {v for v in s if x[s[v]] > 0.5 and v not in erased}
        active = set(ev) - erased
        kept = [d for d in deps if d["source"] in active and d["target"] in active
                and (d["source"], d["target"]) not in sol["disable_dependencies"]]
        kg = nx.DiGraph([(d["source"], d["target"]) for d in kept])
        kg.add_nodes_from(active)
        new_cycles = find_short_cycles(kg, per_component=30)
        if not new_cycles:
            yrs = _earliest_years(data, active, kept, delayed)
            sol["delay_events"] = {v: yrs[v] for v in delayed} if yrs else {}
            ok, errors, cost = validate_solution(data, sol)
            assert ok, f"ILP solution rejected by the judge: {errors}"
            if cost < best_ub - 1e-9:
                best_ub, best_sol = cost, sol
            if res.status == 0:
                status = "optimal"; lb = best_ub; break
        else:
            yrs = _earliest_years(data, active, kept, delayed)
            sol["delay_events"] = {v: yrs[v] for v in delayed} if yrs else {}
            fixed = _strict_heuristic_repair(data, sol)
            if fixed is not None:
                cost = solution_cost(data, fixed)
                if cost < best_ub - 1e-9:
                    best_ub, best_sol = cost, fixed
            for cyc in new_cycles:
                add_cycle(cyc)
        if math.isfinite(best_ub) and best_ub - lb <= 1e-6 * max(1.0, best_ub):
            status = "optimal"; lb = best_ub; break
        if res.status != 0:
            break                                     # HiGHS hit the time limit

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    gap = None if not math.isfinite(best_ub) else (0.0 if best_ub <= 1e-12 else (best_ub - lb) / best_ub * 100)
    return {"UB": best_ub, "LB": lb if status != "infeasible" else math.inf, "gap_percent": gap,
            "optimality_proven": status == "optimal", "status": status, "solution": best_sol,
            "feasible": best_sol is not None and validate_solution(data, best_sol)[0],
            "rounds": rounds, "cycle_constraints": len(seen_cycles),
            "time_s": elapsed, "peak_memory_kib": peak / 1024}
