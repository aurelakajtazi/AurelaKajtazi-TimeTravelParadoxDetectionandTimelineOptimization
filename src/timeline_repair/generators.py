"""Instance generators used in the experiments (all seeded, reproducible)."""
import random


def generate_hard_timeline(n_events, deps_per_event, seed):
    """Random causal graph with forward (causal) and backward (time-travel) dependencies.

    - Event removal costs:      5 to 20 (events are expensive to erase)
    - Dependency disable costs: 1 to 10 (cutting one link is usually cheaper)
    Backward edges (later event -> earlier event) are labelled time_travel_causal,
    so the timestamps stay chronologically consistent and only cycles are paradoxes.
    """
    rng = random.Random(seed * 1_000_003 + n_events * 101 + int(deps_per_event * 10))
    events = [
        {
            "id": f"E{i}",
            "timestamp": 1800 + i,
            "remove_cost": float(rng.randint(5, 20)),
            "removable": True,
        }
        for i in range(n_events)
    ]
    edges = set()
    target_edges = int(round(deps_per_event * n_events))
    while len(edges) < target_edges:
        u, v = rng.sample(range(n_events), 2)
        edges.add((u, v))
    dependencies = [
        {
            "source": f"E{u}",
            "target": f"E{v}",
            "kind": "causal" if u < v else "time_travel_causal",
            "active": True,
            "can_disable": True,
            "disable_cost": float(rng.randint(1, 10)),
        }
        for u, v in sorted(edges)
    ]
    return {
        "name": f"hard_n{n_events}_d{deps_per_event:g}_s{seed}",
        "events": events,
        "dependencies": dependencies,
        "constraints": [],
        "time_travel_operations": [],
        "generator": {"n_events": n_events, "deps_per_event": deps_per_event, "seed": seed},
    }


_DEFAULT_RNG = random.Random(2026)   # same seed as the notebook


def generate_random_timeline(n, extra_edges, rng=None):
    """Random small timeline (chain + extra edges, some backwards). Pass rng for reproducibility."""
    rng = rng or _DEFAULT_RNG

    # Create historical events with random modification costs
    events = []

    for i in range(n):
        events.append({
            "id": f"E{i}",
            "timestamp": 1900 + i * 10,
            "remove_cost": float(rng.randint(2, 10)),
            "removable": True
        })

    # Build a causal chain
    edges = {
        (i, i + 1)
        for i in range(n - 1)
    }

    # Add extra dependencies, including backward connections
    possible_edges = [
        (i, j)
        for i in range(n)
        for j in range(n)
        if i != j and (i, j) not in edges
    ]

    edges.update(rng.sample(possible_edges, extra_edges))

    dependencies = []

    for u, v in sorted(edges):
        dependencies.append({
            "source": f"E{u}",
            "target": f"E{v}",
            "kind": (
                "time_travel_causal"
                if v < u else "causal"
            ),
            "active": True,
            "can_disable": True,
            "disable_cost": float(rng.randint(1, 10))
        })

    return {
        "name": "random_timeline",
        "events": events,
        "dependencies": dependencies,
        "constraints": [],
        "time_travel_operations": []
    }


def generate_strict_timeline(n_events, deps_per_event, seed):
    """Large random timeline with ALL strict features: random years (so chronology
    can be violated), delays, mandatory links, exclusions, blockable time travels."""
    rng = random.Random(seed * 7_919 + n_events * 31 + int(deps_per_event * 10))
    events = [{"id": f"E{i}", "timestamp": 1800 + rng.randint(0, 200),
               "remove_cost": float(rng.randint(5, 20)), "delay_cost": float(rng.randint(2, 12)),
               "modify_cost": float(rng.randint(3, 15)), "removable": rng.random() < 0.95}
              for i in range(n_events)]
    edges = set()
    while len(edges) < int(round(deps_per_event * n_events)):
        u, v = rng.sample(range(n_events), 2)
        edges.add((u, v))
    deps = []
    for u, v in sorted(edges):
        kind = "causal" if u < v else "time_travel_causal"
        required = kind == "causal" and rng.random() < 0.10
        deps.append({"source": f"E{u}", "target": f"E{v}", "kind": kind, "active": True,
                     "required": required, "can_disable": not required,
                     "disable_cost": float(rng.randint(1, 10))})
    constraints = []
    for _ in range(max(1, n_events // 20)):
        p, q = rng.sample(range(n_events), 2)
        constraints.append({"type": "excludes", "if_active": f"E{p}", "excludes": f"E{q}"})
    tts = []
    for k in range(max(1, n_events // 25)):
        a, dpt = rng.sample(range(n_events), 2)
        tts.append({"id": f"TT{k}", "depart": f"E{dpt}", "arrive": f"E{a}", "action": "intervention",
                    "active": True, "block_cost": float(rng.randint(3, 15))})
    return {"name": f"strict_n{n_events}_d{deps_per_event:g}_s{seed}", "events": events,
            "dependencies": deps, "constraints": constraints, "time_travel_operations": tts}


def generate_mixed_timeline(rng):
    """Small random timeline with every feature: years, mandatory links,
    non-removable events, exclusions and a blockable time travel."""
    ids = [chr(65 + i) for i in range(rng.randint(3, 5))]
    events = [{"id": v, "timestamp": rng.choice([1900, 1920, 1940, 1960, 1980]),
               "remove_cost": float(rng.randint(1, 9)), "modify_cost": float(rng.randint(1, 9)),
               "delay_cost": float(rng.randint(1, 9)), "removable": rng.random() < 0.85} for v in ids]
    pairs = {tuple(rng.sample(ids, 2)) for _ in range(rng.randint(2, 5))}
    deps = []
    for u, v in sorted(pairs):
        req = rng.random() < 0.3
        deps.append({"source": u, "target": v, "kind": rng.choice(["causal", "causal", "time_travel_causal"]),
                     "active": True, "required": req, "can_disable": (not req) and rng.random() < 0.8,
                     "disable_cost": float(rng.randint(1, 9))})
    cons, tts = [], []
    if rng.random() < 0.5:
        a, b = rng.sample(ids, 2)
        cons.append({"type": "excludes", "if_active": a, "excludes": b})
        if rng.random() < 0.6:
            tts.append({"id": "TT1", "depart": rng.choice(ids), "arrive": a, "action": "prevent_ancestor",
                        "active": True, "block_cost": float(rng.randint(1, 9))})
    return {"name": "mixed", "events": events, "dependencies": deps, "constraints": cons,
            "time_travel_operations": tts}


def generate_planted_timeline(rng):
    n_loops, n_chrono, n_logic = rng.randint(0, 3), rng.randint(0, 2), rng.randint(0, 2)
    n_segments = n_loops + 2
    seg_len = rng.randint(4, 8)
    n = n_segments * seg_len
    events = [{"id": f"E{i}", "timestamp": 1900 + 5 * i, "remove_cost": float(rng.randint(1, 9)),
               "removable": True, "active": True} for i in range(n)]
    deps = []
    def dep(u, v, kind="causal"):
        deps.append({"source": f"E{u}", "target": f"E{v}", "kind": kind, "active": True,
                     "can_disable": True, "disable_cost": float(rng.randint(1, 9))})
    for i in range(n - 1):                                # backbone
        dep(i, i + 1)
    for _ in range(n):                                    # extra forward dependencies
        u = rng.randrange(n - 1); v = rng.randint(u + 1, min(n - 1, u + 4))
        if not any(d["source"] == f"E{u}" and d["target"] == f"E{v}" for d in deps):
            dep(u, v)
    truth = {"loops": set(), "chronology": set(), "logical": set()}
    # planted loops: one backward time travel inside each of the first n_loops segments
    for k in range(n_loops):
        a = k * seg_len; b = a + seg_len - 1
        dep(b, a, "time_travel_causal"); truth["loops"].add((f"E{b}", f"E{a}"))
    # trap 1: valid time travel into a new event that has no path back (no loop)
    m = len(events)
    events.append({"id": f"E{m}", "timestamp": 1800, "remove_cost": 1.0, "removable": True, "active": True})
    dep(n - 1, m, "time_travel_causal")
    # planted chronology errors: causal dependency into a new, earlier event
    for _ in range(n_chrono):
        m = len(events); u = rng.randrange(n)
        events.append({"id": f"E{m}", "timestamp": 1850, "remove_cost": 1.0, "removable": True, "active": True})
        dep(u, m); truth["chronology"].add((f"E{u}", f"E{m}"))
    # planted logical paradoxes between two active events
    constraints = []
    ids = [e["id"] for e in events[:n]]
    for _ in range(n_logic):
        a, b = rng.sample(ids, 2)
        if (a, b) in truth["logical"]:
            continue
        constraints.append({"type": "excludes", "if_active": a, "excludes": b, "description": "planted"})
        truth["logical"].add((a, b))
    # trap 2: excludes rule whose excluded event is inactive
    m = len(events)
    events.append({"id": f"E{m}", "timestamp": 1990, "remove_cost": 1.0, "removable": True, "active": False})
    constraints.append({"type": "excludes", "if_active": ids[0], "excludes": f"E{m}", "description": "trap"})
    data = {"name": "planted", "events": events, "dependencies": deps,
            "time_travel_operations": [], "constraints": constraints}
    return data, truth
