"""Kinds of paradox, the loop policy, double presence, and one exact repair for every kind."""
# 1) classify_paradoxes(data, mode)
#    Each finding gets a KIND:
#      grandfather paradox      an intervention rules out one of its own causes
#                               ("p !! q" while q -> ... -> p is a causal chain)
#      rule conflict            "p !! q" with no causal chain between them
#      time-travel causal loop  a loop of causes that is closed by a time travel
#      ordinary causal loop     a loop made only of ordinary causes (no time travel)
#      chronology violation     an ordinary cause that happens after its effect
#      double presence          one person in two different places in the same year
#
#    Loop policy (mode):
#      "forbid-loops"           every kind above is a paradox (default)
#      "allow-consistent-loops" a time-travel causal loop that contradicts nothing is
#                               accepted (self-consistency principle); every other kind
#                               is still a paradox
#
# 2) repair_all(data, mode, k)
#    One exact model for every kind: each finding is a set of permitted fixes and at
#    least one fix of every set must be chosen (weighted hitting set):
#      loop C              drop an event of C, or cut a link of C   (rows added lazily)
#      "p !! q"            drop p, or drop q
#      chronology (u, v)   cut (u, v), or drop u, or drop v
#      double presence     drop one of the two events
#    minimise total price. The ILP optimum is proven; k > 1 gives the k cheapest
#    different repairs in price order (no-good constraints). Under the
#    allow-consistent-loops policy, loops through a time travel get no row.

import copy
import time
import numpy as np
import networkx as nx
from scipy.optimize import milp, LinearConstraint, Bounds

from .model import build_cycle_repair_model, residual_graph, find_short_cycles, cycle_row, _rows_to_matrix

MODES = ("forbid-loops", "allow-consistent-loops")
DOUBLE_PRESENCE_WINDOW = 0      # same entity, different place, |year difference| <= this


def _is_time_travel(dep):
    return "time_travel" in str(dep.get("kind", ""))


def _active(data):
    events = {e["id"]: e for e in data["events"] if e.get("active", True)}
    deps = [d for d in data["dependencies"]
            if d.get("active", True) and d["source"] in events and d["target"] in events]
    return events, deps


def double_presence(data, window=DOUBLE_PRESENCE_WINDOW):
    """Pairs of active events where one entity is in two different places at (almost) the same time."""
    events, _ = _active(data)
    by_entity = {}
    for e in events.values():
        for ent in e.get("entities", []) or []:
            by_entity.setdefault(ent, []).append(e)
    conflicts = []
    for ent, evs in by_entity.items():
        evs = sorted(evs, key=lambda e: (e.get("timestamp", 0), str(e["id"])))
        for i, a in enumerate(evs):                       # sorted by year: stop when too far apart
            for b in evs[i + 1:]:
                if b.get("timestamp", 0) - a.get("timestamp", 0) > window:
                    break
                if a.get("location") != b.get("location"):
                    conflicts.append({"type": "double presence", "entity": ent,
                                      "events_involved": [a["id"], b["id"]],
                                      "years": (a.get("timestamp"), b.get("timestamp")),
                                      "locations": (a.get("location"), b.get("location"))})
    return conflicts


def classify_paradoxes(data, mode="forbid-loops"):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    events, deps = _active(data)
    year = {v: events[v].get("timestamp", 0) for v in events}
    g = nx.DiGraph(); g.add_nodes_from(events)
    dep_of = {}
    for d in deps:
        g.add_edge(d["source"], d["target"]); dep_of[(d["source"], d["target"])] = d

    paradoxes, allowed = [], []
    for comp in nx.strongly_connected_components(g):
        v0 = next(iter(comp))
        if len(comp) == 1 and not g.has_edge(v0, v0):
            continue
        h = g.subgraph(comp)
        tt_edges = [e for e in h.edges() if _is_time_travel(dep_of[e])]
        backward = [e for e in h.edges() if year[e[1]] <= year[e[0]]]
        u, v = max(backward, key=lambda e: (year[e[0]] - year[e[1]], _is_time_travel(dep_of[e]), str(e)))
        item = {"events_involved": sorted(comp, key=str),
                "witness_loop": nx.shortest_path(h, v, u) + [v],
                "responsible_dependency": (u, v)}
        # a loop of ordinary dependencies only is never accepted, whatever the policy
        ordinary = nx.DiGraph([e for e in h.edges() if not _is_time_travel(dep_of[e])])
        has_ordinary_loop = ordinary.number_of_edges() > 0 and not nx.is_directed_acyclic_graph(ordinary)
        if not tt_edges or has_ordinary_loop:
            paradoxes.append({**item, "type": "ordinary causal loop",
                              "explanation": "ordinary causes only: an event would precede itself with no time travel involved"})
        else:
            entry = {**item, "type": "time-travel causal loop",
                     "explanation": "the loop is closed by a time travel: these events are their own cause"}
            (allowed if mode == "allow-consistent-loops" else paradoxes).append(entry)

    for d in deps:
        if not _is_time_travel(d) and year[d["source"]] > year[d["target"]]:
            paradoxes.append({"type": "chronology violation", "events_involved": [d["source"], d["target"]],
                              "responsible_dependency": (d["source"], d["target"]),
                              "explanation": f"the effect ({year[d['target']]}) happens before its cause ({year[d['source']]})"})

    for rule in data.get("constraints", []):
        if rule.get("type") != "excludes":
            continue
        p, q = rule.get("if_active"), rule.get("excludes")
        if p in events and q in events:
            chain = nx.shortest_path(g, q, p) if nx.has_path(g, q, p) else None
            paradoxes.append({
                "type": "grandfather paradox" if chain else "rule conflict",
                "events_involved": [p, q], "causal_chain": chain,
                "explanation": (f"{p} rules out {q}, yet {q} is among the causes of {p}" if chain
                                else f"{p} rules out {q}, but both still happen"),
            })

    paradoxes += [{**c, "explanation": f"{c['entity']} would be in {c['locations'][0]} "
                                       f"and in {c['locations'][1]} in {c['years'][0]}"}
                  for c in double_presence(data)]
    counts = {}
    for p in paradoxes:
        counts[p["type"]] = counts.get(p["type"], 0) + 1
    return {"name": data.get("name", "timeline"), "mode": mode, "consistent": not paradoxes,
            "paradoxes": paradoxes, "allowed_loops": allowed, "counts": counts}


def print_classified_report(rep, max_items=8):
    print(f"\nTimeline: {rep['name']}   loop policy: {rep['mode']}   consistent: {rep['consistent']}")
    for i, p in enumerate(rep["paradoxes"][:max_items], 1):
        ev = ", ".join(map(str, p["events_involved"][:10])) + (" ..." if len(p["events_involved"]) > 10 else "")
        print(f"  {i}. {p['type'].upper()}: events {ev}")
        print(f"     {p['explanation']}")
        if "responsible_dependency" in p:
            print(f"     responsible dependency: {p['responsible_dependency'][0]} -> {p['responsible_dependency'][1]}")
    if len(rep["paradoxes"]) > max_items:
        print(f"  ... and {len(rep['paradoxes']) - max_items} more")
    for p in rep["allowed_loops"]:
        print(f"  allowed time-travel loop (consistent, policy allow-consistent-loops): {' -> '.join(map(str, p['witness_loop']))}")


def repair_all(data, mode="forbid-loops", k=1, time_limit=60.0):
    """Exact minimum-cost repair of every paradox type (see the header). Returns the k best repairs."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    t0 = time.perf_counter()
    events, deps, variables, index = build_cycle_repair_model(data)
    year = {e["id"]: e.get("timestamp", 0) for e in events}
    loop_deps = [d for d in deps if not (mode == "allow-consistent-loops" and _is_time_travel(d))]
    keys = [(kind, t) for kind, t, _, _ in variables]
    n = len(keys)
    cost = np.array([c for _, _, c, _ in variables])
    allowed = np.array([1.0 if a else 0.0 for _, _, _, a in variables])

    static = []                                         # rows that are known from the start
    ids = {e["id"] for e in events}
    for rule in data.get("constraints", []):
        if rule.get("type") == "excludes" and rule.get("if_active") in ids and rule.get("excludes") in ids:
            static.append((index[("remove_event", rule["if_active"])], index[("remove_event", rule["excludes"])]))
    for d in deps:
        if not _is_time_travel(d) and year[d["source"]] > year[d["target"]]:
            static.append((index[("disable_dependency", (d["source"], d["target"]))],
                           index[("remove_event", d["source"])], index[("remove_event", d["target"])]))
    for c in double_presence(data):
        a, b = c["events_involved"]
        static.append((index[("remove_event", a)], index[("remove_event", b)]))

    rows, seen = [], set()

    def add_row(cols):
        cols = tuple(sorted(set(cols)))
        if cols not in seen:
            seen.add(cols); rows.append(cols); return 1
        return 0

    for r in static:
        add_row(r)
    g0 = residual_graph(events, loop_deps, set())
    for cyc in find_short_cycles(g0, per_component=50):
        add_row(cycle_row(cyc, index))
    if not rows:
        return {"mode": mode, "repairs": [{"rank": 1, "cost": 0.0, "changes": [], "proven": True,
                             "consistent_after_repair": True}],
                "candidates": 0, "time_s": time.perf_counter() - t0}

    nogoods, repairs, candidates = [], [], 0
    deadline = t0 + time_limit
    while len(repairs) < k and time.perf_counter() < deadline:
        found, proven = None, False
        while time.perf_counter() < deadline:
            cons = [LinearConstraint(_rows_to_matrix(rows, n), lb=1, ub=np.inf)]
            for S in nogoods:
                a = np.zeros(n); a[list(S)] = 1.0
                cons.append(LinearConstraint(a.reshape(1, -1), lb=-np.inf, ub=len(S) - 1))
            res = milp(cost, constraints=cons, integrality=np.ones(n), bounds=Bounds(np.zeros(n), allowed),
                       options={"time_limit": max(1.0, deadline - time.perf_counter()), "disp": False})
            candidates += 1
            if res.x is None:
                break
            chosen = {keys[j] for j in range(n) if res.x[j] > 0.5}
            new = find_short_cycles(residual_graph(events, loop_deps, chosen), per_component=30)
            if not new:
                found, proven = chosen, res.status == 0
                break
            for cyc in new:
                add_row(cycle_row(cyc, index))
        if found is None:
            break
        S = tuple(sorted(index[key] for key in found))
        nogoods.append(S)
        repairs.append({"rank": len(repairs) + 1, "cost": float(sum(variables[j][2] for j in S)),
                        "changes": sorted(found, key=str), "proven": proven})
        if not S:
            break

    for r in repairs:                                   # independent check of each repair
        repaired = apply_changes(data, r["changes"])
        r["consistent_after_repair"] = classify_paradoxes(repaired, mode)["consistent"]
    return {"mode": mode, "repairs": repairs, "candidates": candidates, "time_s": time.perf_counter() - t0}


def apply_changes(data, changes):
    """Copy of the timeline with the chosen events removed and dependencies disabled."""
    out = copy.deepcopy(data)
    removed = {t for kind, t in changes if kind == "remove_event"}
    disabled = {tuple(t) for kind, t in changes if kind == "disable_dependency"}
    for e in out["events"]:
        if e["id"] in removed:
            e["active"] = False
    for d in out["dependencies"]:
        if (d["source"], d["target"]) in disabled:
            d["active"] = False
    return out
