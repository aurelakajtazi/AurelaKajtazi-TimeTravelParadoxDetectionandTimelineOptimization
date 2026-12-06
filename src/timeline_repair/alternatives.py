"""Paradox report, k best alternative timelines (exact), branching, repair-sequence check."""
from .model import _rows_to_matrix, build_cycle_repair_model, cycle_row, find_short_cycles, residual_graph
# 1) paradox_report(data)
#    For every paradox: the events involved, one concrete causal loop (witness),
#    and the RESPONSIBLE dependency. In any cycle the years cannot increase all
#    the way around, so at least one dependency points backwards in time
#    (target year <= source year). That dependency is the responsible one
#    (usually a time-travel dependency). Also lists chronology violations
#    and logical contradictions ("excludes" rules).
#
# 2) k_best_alternative_timelines(data, k)
#    The k cheapest DIFFERENT repaired timelines, in order of cost, proven by ILP.
#    After finding repair S we add the "no-good" constraint
#        sum_{j in S} x_j <= |S| - 1
#    so S and every repair that contains S are excluded. The next ILP optimum
#    is therefore the next-cheapest repair that is not just S plus extra changes.
#    The user input MAX_ALTERNATIVE_TIMELINES limits how many are produced.
#
# 3) create_branch_timeline(data, changes)
#    Branching ("create an alternative timeline"): when the repair disables a
#    time-travel dependency u -> v, the traveller's arrival is not deleted: it
#    starts a NEW branch timeline that holds copies of v and everything that
#    follows from v. The main timeline stays consistent, the branch keeps the
#    alteration, and we check that main + branches together contain no loop.
#
# 4) validate_repair_sequence(data, changes)
#    Applies the changes one at a time and shows how many paradox loops remain
#    after each step (a step-by-step check of the repair).

import copy
import math
import time
import numpy as np
import networkx as nx
from scipy.optimize import milp, LinearConstraint, Bounds


MAX_ALTERNATIVE_TIMELINES = 5


ALTERNATIVE_TIME_LIMIT = 30.0


def _is_time_travel(dep):
    return "time_travel" in str(dep.get("kind", ""))


def paradox_report(data):
    events = {e["id"]: e for e in data["events"] if e.get("active", True)}
    deps = [d for d in data["dependencies"]
            if d.get("active", True) and d["source"] in events and d["target"] in events]
    year = {v: events[v].get("timestamp", 0) for v in events}
    g = nx.DiGraph()
    g.add_nodes_from(events)
    dep_of = {}
    for d in deps:
        g.add_edge(d["source"], d["target"])
        dep_of[(d["source"], d["target"])] = d
    tt_ops = {(op.get("depart"), op.get("arrive")): op for op in data.get("time_travel_operations", [])}

    causal_paradoxes = []
    for comp in nx.strongly_connected_components(g):
        if len(comp) == 1 and not g.has_edge(next(iter(comp)), next(iter(comp))):
            continue
        h = g.subgraph(comp)
        backward = [(u, v) for u, v in h.edges() if year[v] <= year[u]]
        # responsible dependency: the largest jump back in time inside the loop
        u, v = max(backward, key=lambda e: (year[e[0]] - year[e[1]], _is_time_travel(dep_of[e]), str(e)))
        loop = nx.shortest_path(h, v, u) + [v]          # v -> ... -> u -> v
        d = dep_of[(u, v)]
        op = tt_ops.get((u, v))
        causal_paradoxes.append({
            "type": "causal loop",
            "events_involved": sorted(comp, key=str),
            "witness_loop": loop,
            "responsible_dependency": (u, v),
            "responsible_kind": d.get("kind", "causal"),
            "years": (year[u], year[v]),
            "time_travel_operation": op.get("id") if op else None,
            "backward_dependencies_in_loop": len(backward),
        })

    chronology = [
        {"type": "chronology violation", "dependency": (d["source"], d["target"]),
         "years": (year[d["source"]], year[d["target"]])}
        for d in deps if d.get("kind", "causal") == "causal" and year[d["source"]] > year[d["target"]]
    ]

    logical = []
    for rule in data.get("constraints", []):
        if rule.get("type") != "excludes":
            continue
        a, b = rule.get("if_active"), rule.get("excludes")
        if a in events and b in events:
            chain = nx.shortest_path(g, b, a) if nx.has_path(g, b, a) else None
            logical.append({"type": "logical contradiction", "events_involved": [a, b],
                            "causal_chain": chain, "reason": rule.get("description", "")})

    return {
        "name": data.get("name", "timeline"),
        "consistent": not (causal_paradoxes or chronology or logical),
        "causal_paradoxes": causal_paradoxes,
        "chronology_violations": chronology,
        "logical_contradictions": logical,
        "time_travels": len(data.get("time_travel_operations", []))
                        + sum(1 for d in deps if _is_time_travel(d) and (d["source"], d["target"]) not in tt_ops),
    }


def print_paradox_report(rep, max_items=5):
    print(f"\nTimeline: {rep['name']}   consistent: {rep['consistent']}   "
          f"time travels: {rep['time_travels']}")
    for i, p in enumerate(rep["causal_paradoxes"][:max_items], 1):
        u, v = p["responsible_dependency"]
        ev = p["events_involved"]
        ev_txt = ", ".join(map(str, ev[:12])) + (f", ... ({len(ev)} events)" if len(ev) > 12 else "")
        print(f"  PARADOX {i} (causal loop): events {ev_txt}")
        print(f"     loop: {' -> '.join(map(str, p['witness_loop'][:15]))}"
              + (" ..." if len(p["witness_loop"]) > 15 else ""))
        tt = f", operation {p['time_travel_operation']}" if p["time_travel_operation"] else ""
        print(f"     responsible dependency: {u} -> {v} ({p['responsible_kind']}, "
              f"{p['years'][0]} -> {p['years'][1]}{tt})")
    if len(rep["causal_paradoxes"]) > max_items:
        print(f"  ... and {len(rep['causal_paradoxes']) - max_items} more causal loops")
    for c in rep["chronology_violations"][:max_items]:
        print(f"  CHRONOLOGY: {c['dependency'][0]} ({c['years'][0]}) -> {c['dependency'][1]} ({c['years'][1]})")
    for c in rep["logical_contradictions"][:max_items]:
        chain = " -> ".join(c["causal_chain"]) if c["causal_chain"] else "none"
        print(f"  LOGICAL: {c['events_involved'][0]} excludes {c['events_involved'][1]}; "
              f"causal chain {chain}; {c['reason']}")


def k_best_alternative_timelines(data, k=None, time_limit_each=ALTERNATIVE_TIME_LIMIT):
    if k is None:
        k = int(data.get("max_alternative_timelines", MAX_ALTERNATIVE_TIMELINES))
    max_candidates = int(data.get("max_candidate_timelines", 10**9))
    t0 = time.perf_counter()
    events, deps, variables, index = build_cycle_repair_model(data)
    g0 = residual_graph(events, deps, set())
    in_cycle = set()
    for comp in nx.strongly_connected_components(g0):
        if len(comp) > 1 or g0.has_edge(next(iter(comp)), next(iter(comp))):
            in_cycle |= comp
    keys = [(kind, t) for kind, t, _, _ in variables]
    n = len(keys)
    cost = np.array([c for _, _, c, _ in variables])
    upper = np.zeros(n)
    for j, (kind, t, c, allowed) in enumerate(variables):
        inside = (t in in_cycle) if kind == "remove_event" else (t[0] in in_cycle and t[1] in in_cycle)
        upper[j] = 1.0 if (allowed and inside) else 0.0
    n_free = int(upper.sum())

    rows, seen = [], set()

    def add_cycles(cycles):
        added = 0
        for cyc in cycles:
            cols = tuple(sorted(set(cycle_row(cyc, index))))
            if cols not in seen:
                seen.add(cols); rows.append(cols); added += 1
        return added

    add_cycles(find_short_cycles(g0, per_component=50))
    nogoods, alternatives, candidates = [], [], 0

    if not in_cycle:   # already consistent: the original timeline is the only one needed
        alternatives.append({"rank": 1, "cost": 0.0, "changes": [], "proven": True})
    while len(alternatives) < k and in_cycle and candidates < max_candidates:
        deadline = time.perf_counter() + time_limit_each
        proven, found = False, None
        while time.perf_counter() < deadline and candidates < max_candidates:
            cons = []
            if rows:
                cons.append(LinearConstraint(_rows_to_matrix(rows, n), lb=1, ub=np.inf))
            for S in nogoods:
                a = np.zeros(n); a[list(S)] = 1.0
                cons.append(LinearConstraint(a.reshape(1, -1), lb=-np.inf, ub=len(S) - 1))
            res = milp(cost, constraints=cons, integrality=np.ones(n), bounds=Bounds(np.zeros(n), upper),
                       options={"time_limit": max(1.0, deadline - time.perf_counter()), "disp": False})
            candidates += 1
            if res.x is None:          # infeasible: no further distinct repair exists
                break
            chosen = {keys[j] for j in range(n) if res.x[j] > 0.5}
            new = find_short_cycles(residual_graph(events, deps, chosen), per_component=30)
            if not new:
                found, proven = chosen, (res.status == 0)
                break
            add_cycles(new)
        if found is None:
            break
        S = tuple(sorted(index[key] for key in found))
        if not S:
            break
        nogoods.append(S)
        alternatives.append({
            "rank": len(alternatives) + 1,
            "cost": float(sum(variables[j][2] for j in S)),
            "changes": sorted(found, key=str),
            "proven": proven,
        })

    for alt in alternatives:   # independent check of every alternative timeline
        alt["consistent"] = nx.is_directed_acyclic_graph(residual_graph(events, deps, set(alt["changes"])))
    space_log10 = n_free * math.log10(2)
    return {
        "name": data.get("name", "timeline"),
        "requested_k": k,
        "alternatives": alternatives,
        "candidate_timelines_examined": candidates,
        "search_space_log10": space_log10,
        "pruned_percent": 100.0 * (1 - candidates / 2 ** n_free) if n_free < 1000 else 100.0,
        "time_s": time.perf_counter() - t0,
    }


def create_branch_timeline(data, changes):
    events = {e["id"]: e for e in data["events"] if e.get("active", True)}
    deps = [d for d in data["dependencies"]
            if d.get("active", True) and d["source"] in events and d["target"] in events]
    chosen = set(map(lambda c: (c[0], tuple(c[1]) if isinstance(c[1], list) else c[1]), changes))
    removed = {t for kind, t in chosen if kind == "remove_event"}
    disabled = {t for kind, t in chosen if kind == "disable_dependency"}

    main = copy.deepcopy(data)
    for e in main["events"]:
        if e["id"] in removed:
            e["active"] = False
    for d in main["dependencies"]:
        if (d["source"], d["target"]) in disabled:
            d["active"] = False

    full = nx.DiGraph([(d["source"], d["target"]) for d in deps])
    branches = []
    for d in deps:
        u, v = d["source"], d["target"]
        if (u, v) in disabled and _is_time_travel(d):
            bid = f"B{len(branches) + 1}"
            # the arrival event and everything that follows from it, copied into the branch
            # (following only dependencies that are still active after the repair)
            after = nx.DiGraph([(a, b) for a, b in full.edges()
                                if (a, b) not in disabled and a not in removed and b not in removed])
            after.add_node(v)
            reach = ({v} | nx.descendants(after, v)) - removed
            branches.append({
                "branch_id": bid,
                "created_by": (u, v),
                "arrival_event": v,
                "events": sorted((f"{bid}:{x}" for x in reach), key=str),
                "dependencies": [(f"{bid}:{a}", f"{bid}:{b}") for a, b in after.edges()
                                 if a in reach and b in reach]
                                + [(u, f"{bid}:{v}")],
            })

    # multiverse check: main timeline + all branches together contain no loop
    world = residual_graph([e for e in main["events"] if e.get("active", True)],
                           [d for d in main["dependencies"] if d.get("active", True)], set())
    for b in branches:
        world.add_nodes_from(b["events"])
        world.add_edges_from(b["dependencies"])
    return {"main_timeline": main, "branches": branches,
            "multiverse_consistent": nx.is_directed_acyclic_graph(world)}


def count_paradox_loops(graph):
    return sum(1 for c in nx.strongly_connected_components(graph)
               if len(c) > 1 or graph.has_edge(next(iter(c)), next(iter(c))))


def validate_repair_sequence(data, changes):
    events, deps, variables, index = build_cycle_repair_model(data)
    applied, steps = set(), []
    steps.append(("start", count_paradox_loops(residual_graph(events, deps, applied)), 0.0))
    total = 0.0
    for ch in changes:
        ch = (ch[0], tuple(ch[1]) if isinstance(ch[1], list) else ch[1])
        applied.add(ch)
        total += variables[index[ch]][2]
        steps.append((ch, count_paradox_loops(residual_graph(events, deps, applied)), total))
    return steps
