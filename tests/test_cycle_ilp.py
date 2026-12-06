"""ILP v1, v2 and v3 must return the exact optimum (checked against brute force)."""
import random

import pytest

from timeline_repair import ilp_cycle_repair, ilp_cycle_repair_v2, ilp_cycle_repair_v3
from timeline_repair.exhaustive import exhaustive_cycle_repair
from timeline_repair.generators import generate_random_timeline, generate_hard_timeline


@pytest.mark.parametrize("solver", [ilp_cycle_repair, ilp_cycle_repair_v2, ilp_cycle_repair_v3])
def test_equal_to_exhaustive_on_random_tiny(solver):
    rng = random.Random(5)
    for _ in range(100):
        data = generate_random_timeline(rng.randint(4, 5), rng.randint(1, 3), rng=rng)
        exact = exhaustive_cycle_repair(data)["optimal_cost"]
        r = solver(data)
        assert r["feasible"] and r["optimality_proven"]
        assert abs(r["UB"] - exact) < 1e-9


@pytest.mark.parametrize("name", ["03_simple_paradox", "04_two_paradoxes", "06_synthetic_dag_50",
                                  "07_synthetic_cycle_100"])
def test_dataset_scenarios(scenarios, name):
    data = scenarios[name]
    r = ilp_cycle_repair_v3(data, time_limit=30)
    assert r["optimality_proven"] and r["feasible"]
    assert abs(r["UB"] - ilp_cycle_repair(data, time_limit=30)["UB"]) < 1e-9


def test_v3_matches_v1_on_benchmark():
    data = generate_hard_timeline(50, 3.0, 1)
    a, b = ilp_cycle_repair(data, time_limit=60), ilp_cycle_repair_v3(data, time_limit=60)
    assert a["optimality_proven"] and b["optimality_proven"] and a["UB"] == b["UB"]
    assert b["LB"] <= b["UB"]
