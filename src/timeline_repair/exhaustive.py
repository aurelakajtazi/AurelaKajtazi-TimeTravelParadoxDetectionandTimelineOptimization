"""Brute-force references used only to verify the exact solvers on small instances."""
from .model import build_cycle_repair_model, residual_graph
import networkx as nx
from time import perf_counter
import itertools


def exhaustive_cycle_repair(data):

    # Build the original graph of active causal dependencies
    graph = nx.DiGraph()

    events = {
        event["id"]: event
        for event in data["events"]
    }

    graph.add_nodes_from(events.keys())

    for dep in data["dependencies"]:
        if dep.get("active", True):
            graph.add_edge(
                dep["source"],
                dep["target"]
            )

    actions = []

    # Generate all permitted event-removal operations
    for event in data["events"]:
        if event.get("removable", True):
            actions.append({
                "operation": "remove_event",
                "target": event["id"],
                "cost": float(event["remove_cost"])
            })

    # Generate all permitted dependency-disabling operations
    for dep in data["dependencies"]:
        if dep.get("active", True) and dep.get("can_disable", True):
            actions.append({
                "operation": "disable_dependency",
                "target": (dep["source"], dep["target"]),
                "cost": float(dep["disable_cost"])
            })

    # Keep exhaustive enumeration limited to small instances
    if len(actions) > 16:
        raise ValueError("Too many actions for exhaustive search")

    if any(action["cost"] < 0 for action in actions):
        raise ValueError("Negative repair costs are not supported")

    best_cost = float("inf")
    best_actions = []
    combinations_checked = 0
    valid_combinations = 0

    start = perf_counter()

    # Enumerate every possible subset of repair operations
    for mask in range(1 << len(actions)):

        combinations_checked += 1
        candidate_graph = graph.copy()
        selected_actions = []
        current_cost = 0.0

        for i, action in enumerate(actions):

            if mask & (1 << i):
                selected_actions.append(action)
                current_cost += action["cost"]

                if action["operation"] == "remove_event":
                    candidate_graph.remove_node(
                        action["target"]
                    )

                else:
                    u, v = action["target"]

                    if candidate_graph.has_edge(u, v):
                        candidate_graph.remove_edge(u, v)

        # Check whether the resulting graph is acyclic
        if nx.is_directed_acyclic_graph(candidate_graph):

            valid_combinations += 1

            if current_cost < best_cost:
                best_cost = current_cost
                best_actions = selected_actions

    elapsed = perf_counter() - start

    return {
        "optimal_cost": best_cost,
        "best_actions": best_actions,
        "combinations_checked": combinations_checked,
        "valid_combinations": valid_combinations,
        "execution_time": elapsed
    }


def exhaustive_minimal_repairs(data):
    """Every valid repair that contains no smaller valid repair, sorted by cost (brute force)."""
    events, deps, variables, index = build_cycle_repair_model(data)
    allowed = [(kind, t) for kind, t, _, ok in variables if ok]
    valid = []
    for r in range(len(allowed) + 1):
        for subset in itertools.combinations(allowed, r):
            s = set(subset)
            if any(m <= s for m in valid):      # contains a smaller valid repair
                continue
            if nx.is_directed_acyclic_graph(residual_graph(events, deps, s)):
                valid.append(s)
    return sorted(sum(variables[index[key]][2] for key in s) for s in valid)
