"""Cycle-repair model: variables, residual graph, cycle rows (shared by all ILPs)."""
import math
import networkx as nx
from scipy.sparse import csr_matrix


def build_cycle_repair_model(data):
    """Collect variables (one per event and per active dependency) and their costs."""
    events = [e for e in data["events"] if e.get("active", True)]
    event_ids = {e["id"] for e in events}
    deps = [
        d for d in data["dependencies"]
        if d.get("active", True)
        and d["source"] in event_ids and d["target"] in event_ids
    ]
    pairs = [(d["source"], d["target"]) for d in deps]
    if len(pairs) != len(set(pairs)):
        raise ValueError("Parallel dependencies (same source and target) are not supported yet")

    variables = []   # (kind, target, cost, allowed)
    for e in events:
        allowed = bool(e.get("removable", True))
        variables.append(("remove_event", e["id"], float(e.get("remove_cost", 0.0)), allowed))
    for d in deps:
        allowed = bool(d.get("can_disable", True))
        variables.append(("disable_dependency", (d["source"], d["target"]), float(d.get("disable_cost", 0.0)), allowed))

    for kind, target, cost, allowed in variables:
        if allowed and (not math.isfinite(cost) or cost < 0):
            raise ValueError(f"Invalid cost for {kind} {target}: {cost}")

    index = {(kind, target): j for j, (kind, target, _, _) in enumerate(variables)}
    return events, deps, variables, index


def residual_graph(events, deps, chosen):
    """Graph that remains after removing the chosen events and disabling the chosen dependencies."""
    g = nx.DiGraph()
    g.add_nodes_from(e["id"] for e in events if ("remove_event", e["id"]) not in chosen)
    for d in deps:
        u, v = d["source"], d["target"]
        if u in g and v in g and ("disable_dependency", (u, v)) not in chosen:
            g.add_edge(u, v)
    return g


def find_short_cycles(graph, per_component=10):
    """Return up to `per_component` short cycles from every cyclic SCC (as node lists)."""
    cycles = []
    for comp in nx.strongly_connected_components(graph):
        if len(comp) == 1:
            v = next(iter(comp))
            if graph.has_edge(v, v):
                cycles.append([v])
            continue
        h = graph.subgraph(comp).copy()
        for _ in range(per_component):
            try:
                cycle_edges = nx.find_cycle(h)
            except nx.NetworkXNoCycle:
                break
            start = cycle_edges[0][0]
            # Shortest cycle through `start`: shortest path start -> p, plus edge p -> start
            best = [a for a, _ in cycle_edges]
            for p in h.predecessors(start):
                try:
                    path = nx.shortest_path(h, start, p)
                except nx.NetworkXNoPath:
                    continue
                if len(path) < len(best):
                    best = path
            cycles.append(best)
            h.remove_edge(best[-1], best[0])   # find a different cycle next time
    return cycles


def cycle_row(cycle, index):
    """Column indices of the variables that can break this cycle."""
    cols = [index[("remove_event", v)] for v in cycle]
    k = len(cycle)
    cols += [index[("disable_dependency", (cycle[i], cycle[(i + 1) % k]))] for i in range(k)]
    return cols


def greedy_completion(events, deps, variables, index, chosen):
    """Turn a (possibly infeasible) choice into a feasible repair by greedily breaking leftover cycles."""
    chosen = set(chosen)
    while True:
        g = residual_graph(events, deps, chosen)
        try:
            cycle_edges = nx.find_cycle(g)
        except nx.NetworkXNoCycle:
            return chosen
        options = []
        for u, v in cycle_edges:
            for key in (("remove_event", u), ("disable_dependency", (u, v))):
                _, _, cost, allowed = variables[index[key]]
                if allowed:
                    options.append((cost, str(key), key))
        if not options:
            return None   # some cycle cannot be broken: infeasible instance
        chosen.add(min(options)[2])


def _rows_to_matrix(rows, n):
    """Sparse 0/1 matrix with one row per cycle constraint."""
    data_, ri, ci = [], [], []
    for r, cols in enumerate(rows):
        for c in cols:
            ri.append(r); ci.append(c); data_.append(1.0)
    return csr_matrix((data_, (ri, ci)), shape=(len(rows), n))
