"""Declarative strict model (remove, erase, disable, delay, modify, block) and the shared validator."""
# One written model (see the markdown cell above this one) and ONE judge,
# validate_solution(), used for every algorithm from now on.
#
# A SOLUTION is a plain dictionary of decisions, independent of any search:
#   {
#     "remove_events":         set of event ids               (cost remove_cost)
#     "disable_dependencies":  set of (source, target) pairs  (cost disable_cost)
#     "delay_events":          {event id: new year}           (cost delay_cost, once per event)
#     "modify_events":         set of event ids               (cost modify_cost)
#     "block_time_travel":     set of time-travel op ids      (cost block_cost)
#   }
# Its cost is the sum of the costs of the chosen decisions, so the ORDER in
# which a search applies operations no longer matters.

import math
from itertools import combinations
import networkx as nx


BLOCKING_MAY_ERASE_NON_REMOVABLE = False


def empty_solution():
    return {"remove_events": set(), "disable_dependencies": set(), "delay_events": {},
            "modify_events": set(), "block_time_travel": set()}


def solution_cost(data, sol):
    """Objective value: every chosen decision is paid exactly once."""
    ev = {e["id"]: e for e in data["events"]}
    dep = {(d["source"], d["target"]): d for d in data["dependencies"]}
    tt = {t["id"]: t for t in data.get("time_travel_operations", [])}
    return (sum(float(ev[v]["remove_cost"]) for v in sol["remove_events"])
            + sum(float(dep[e]["disable_cost"]) for e in sol["disable_dependencies"])
            + sum(float(ev[v]["delay_cost"]) for v in sol["delay_events"])
            + sum(float(ev[v]["modify_cost"]) for v in sol["modify_events"])
            + sum(float(tt[t]["block_cost"]) for t in sol["block_time_travel"]))


def validate_solution(data, sol):
    """THE judge. Returns (is_valid, list of violated constraints, cost).

    Constraint numbers match the mathematical model in the markdown cell.
    """
    ev = {e["id"]: e for e in data["events"]}
    deps = [d for d in data["dependencies"] if d.get("active", True)]
    tts = {t["id"]: t for t in data.get("time_travel_operations", []) if t.get("active", True)}
    errors = []

    # (C0) Only permitted decisions
    for v in sol["remove_events"]:
        if v not in ev or not ev[v].get("removable", True):
            errors.append(f"C0: event {v} is not removable")
    for e in sol["disable_dependencies"]:
        d = next((x for x in deps if (x["source"], x["target"]) == tuple(e)), None)
        if d is None or not d.get("can_disable", False) or d.get("required", False):
            errors.append(f"C0: dependency {e} cannot be disabled")
    for v, year in sol["delay_events"].items():
        if v not in ev or "delay_cost" not in ev[v]:
            errors.append(f"C0: event {v} cannot be delayed")
        elif year < ev[v]["timestamp"]:
            errors.append(f"C0: event {v} can only move later, not earlier")
    for v in sol["modify_events"]:
        if v not in ev or "modify_cost" not in ev[v]:
            errors.append(f"C0: event {v} cannot be modified")
    for t in sol["block_time_travel"]:
        if t not in tts or "block_cost" not in tts[t]:
            errors.append(f"C0: time travel {t} cannot be blocked")
        elif not BLOCKING_MAY_ERASE_NON_REMOVABLE and not ev[tts[t]["arrive"]].get("removable", True):
            errors.append(f"C0: blocking {t} would erase non-removable event {tts[t]['arrive']}")

    # Which events still happen (a blocked time travel erases its arrival event)
    erased = set(sol["remove_events"]) | {tts[t]["arrive"] for t in sol["block_time_travel"] if t in tts}
    active = {v for v in ev if ev[v].get("active", True) and v not in erased}
    year = {v: sol["delay_events"].get(v, ev[v]["timestamp"]) for v in active}
    disabled = {tuple(e) for e in sol["disable_dependencies"]}
    kept = [d for d in deps if d["source"] in active and d["target"] in active
            and (d["source"], d["target"]) not in disabled]

    # (C1) No causal loop among kept dependencies
    g = nx.DiGraph()
    g.add_nodes_from(active)
    g.add_edges_from((d["source"], d["target"]) for d in kept)
    if not nx.is_directed_acyclic_graph(g):
        errors.append("C1: a causal cycle remains: " + " -> ".join(str(u) for u, _ in nx.find_cycle(g)))

    # (C2) Ordinary causes happen no later than their effects
    for d in kept:
        if d.get("kind", "causal") == "causal" and year[d["source"]] > year[d["target"]]:
            errors.append(f"C2: {d['source']} ({year[d['source']]}) -> {d['target']} ({year[d['target']]})")

    # (C3) Mandatory dependency: if the effect happens, its cause happens and the link is kept
    for d in deps:
        if d.get("required", False) and d["target"] in active:
            if d["source"] not in active or (d["source"], d["target"]) in disabled:
                errors.append(f"C3: {d['target']} needs {d['source']}")

    # (C4) Logical exclusions, unless the trigger event was modified
    for rule in data.get("constraints", []):
        if rule.get("type") == "excludes" and rule["if_active"] not in sol["modify_events"]:
            if rule["if_active"] in active and rule["excludes"] in active:
                errors.append(f"C4: {rule['if_active']} excludes {rule['excludes']}")

    cost = solution_cost(data, sol) if not any(e.startswith("C0") for e in errors) else math.inf
    return len(errors) == 0, errors, cost


def changes_to_solution(changes):
    """Convert a list of operations from the earlier optimizers into a solution dictionary."""
    sol = empty_solution()
    for c in changes:
        op, target = c["operation"], c["target"]
        if op == "remove_event":
            sol["remove_events"].add(target)
        elif op == "disable_dependency":
            sol["disable_dependencies"].add(tuple(target))
        elif op == "delay_event":
            sol["delay_events"][target] = max(sol["delay_events"].get(target, -math.inf), c["new_year"])
        elif op == "modify_event":
            sol["modify_events"].add(target)
        elif op == "block_time_travel":
            sol["block_time_travel"].add(target)
    return sol


def _earliest_years(data, active, kept, delayed):
    """Smallest feasible years for a given set of delayed events (or None if impossible).

    Delayed events take year = max(own year, years of their ordinary causes),
    computed in topological order; every other event keeps its year.
    Theorem: if ANY choice of new years for `delayed` satisfies C2, this one does,
    so a search only has to decide WHICH events to delay, not the exact year.
    """
    ev = {e["id"]: e for e in data["events"]}
    g = nx.DiGraph()
    g.add_nodes_from(active)
    g.add_edges_from((d["source"], d["target"]) for d in kept if d.get("kind", "causal") == "causal")
    if not nx.is_directed_acyclic_graph(g):
        return None
    year = {}
    for v in nx.topological_sort(g):
        need = max([year[u] for u in g.predecessors(v)], default=-math.inf)
        own = ev[v]["timestamp"]
        if v in delayed:
            year[v] = max(own, need)
        elif need > own:
            return None
        else:
            year[v] = own
    return year


def declarative_operations(data):
    """Every permitted decision of the model (used by the exhaustive search)."""
    ops = []
    for e in data["events"]:
        if e.get("active", True) and e.get("removable", True):
            ops.append(("remove_events", e["id"], float(e["remove_cost"])))
    for d in data["dependencies"]:
        if d.get("active", True) and d.get("can_disable", False) and not d.get("required", False):
            ops.append(("disable_dependencies", (d["source"], d["target"]), float(d["disable_cost"])))
    for e in data["events"]:
        if e.get("active", True) and "delay_cost" in e:
            ops.append(("delay_events", e["id"], float(e["delay_cost"])))
    triggers = {r["if_active"] for r in data.get("constraints", []) if r.get("type") == "excludes"}
    for e in data["events"]:
        if e["id"] in triggers and "modify_cost" in e:
            ops.append(("modify_events", e["id"], float(e["modify_cost"])))
    ev = {e["id"]: e for e in data["events"]}
    for t in data.get("time_travel_operations", []):
        if t.get("active", True) and "block_cost" in t and (
                BLOCKING_MAY_ERASE_NON_REMOVABLE or ev[t["arrive"]].get("removable", True)):
            ops.append(("block_time_travel", t["id"], float(t["block_cost"])))
    return ops


def exhaustive_declarative_repair(data, max_operations=20):
    """Exact optimum of the declarative model by checking every subset of decisions.

    Subsets are visited by increasing size and pruned by cost, but every subset
    that could beat the incumbent is checked with validate_solution().
    """
    ops = declarative_operations(data)
    if len(ops) > max_operations:
        raise ValueError(f"{len(ops)} operations: too many for exhaustive search")
    best_cost, best_sol, checked = math.inf, None, 0
    for size in range(len(ops) + 1):
        for subset in combinations(range(len(ops)), size):
            cost = sum(ops[i][2] for i in subset)
            if cost >= best_cost - 1e-12:
                continue
            checked += 1
            sol = empty_solution()
            delayed = set()
            for i in subset:
                kind, target, _ = ops[i]
                if kind == "delay_events":
                    delayed.add(target)
                else:
                    sol[kind].add(target)
            # choose the earliest feasible new years for the delayed events
            tts = {t["id"]: t for t in data.get("time_travel_operations", [])}
            erased = sol["remove_events"] | {tts[t]["arrive"] for t in sol["block_time_travel"]}
            active = {e["id"] for e in data["events"] if e.get("active", True) and e["id"] not in erased}
            kept = [d for d in data["dependencies"] if d.get("active", True)
                    and d["source"] in active and d["target"] in active
                    and (d["source"], d["target"]) not in sol["disable_dependencies"]]
            if not delayed <= active:
                continue                  # delaying an erased event is pointless (never optimal)
            years = _earliest_years(data, active, kept, delayed)
            if years is None:
                continue
            sol["delay_events"] = {v: years[v] for v in delayed}
            ok, _, _ = validate_solution(data, sol)
            if ok:
                best_cost, best_sol = cost, sol
    return {"optimal_cost": best_cost, "solution": best_sol, "operations": len(ops), "subsets_checked": checked}
