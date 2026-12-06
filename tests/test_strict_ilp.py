"""Strict model: the ILP optimum equals exhaustive search under both blocking rules."""
import math
import random

import pytest

import timeline_repair.strict_model as strict_model
from timeline_repair import strict_ilp_repair, exhaustive_declarative_repair, validate_solution
from timeline_repair.generators import generate_mixed_timeline


@pytest.mark.parametrize("rule", [False, True])
def test_strict_ilp_equals_exhaustive(rule, monkeypatch):
    monkeypatch.setattr(strict_model, "BLOCKING_MAY_ERASE_NON_REMOVABLE", rule)
    rng = random.Random(11)
    for _ in range(100):
        data = generate_mixed_timeline(rng)
        r = strict_ilp_repair(data)
        exact = exhaustive_declarative_repair(data)["optimal_cost"]
        if math.isinf(exact):
            assert r["status"] == "infeasible"
        else:
            assert r["feasible"] and r["optimality_proven"] and abs(r["UB"] - exact) < 1e-9
            assert validate_solution(data, r["solution"])[0]


@pytest.mark.parametrize("name", ["03_simple_paradox", "04_two_paradoxes", "05_invalid_chronology",
                                  "08_grandfather_logical_future"])
def test_strict_dataset_scenarios(scenarios, name):
    data = scenarios[name]
    r = strict_ilp_repair(data)
    assert r["optimality_proven"]
    assert abs(r["UB"] - exhaustive_declarative_repair(data)["optimal_cost"]) < 1e-9
