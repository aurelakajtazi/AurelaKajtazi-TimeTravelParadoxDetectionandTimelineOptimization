"""Kinds of paradox, loop policy, double presence, timeline notation and the unified exact repair."""
import itertools
import random
from pathlib import Path

import networkx as nx
import pytest

from timeline_repair import classify_paradoxes, repair_all, load_timeline, parse_notation
from timeline_repair.model import build_cycle_repair_model
from timeline_repair.paradox_types import apply_changes
from timeline_repair.notation import NotationError
from timeline_repair.generators import generate_random_timeline

SCEN = Path(__file__).resolve().parents[1] / "data" / "scenarios"


def test_course_example_notation():
    data = load_timeline(SCEN / "00_course_example.timeline")
    rep = classify_paradoxes(data)
    assert rep["counts"] == {"time-travel causal loop": 1}
    assert rep["paradoxes"][0]["responsible_dependency"] == ("E4", "E1")
    best = repair_all(data, k=2)["repairs"]
    assert [r["cost"] for r in best] == [5.0, 10.0] and all(r["proven"] for r in best)
    assert classify_paradoxes(data, "allow-consistent-loops")["consistent"]


def test_every_kind_found_and_repaired_jointly():
    data = load_timeline(SCEN / "09_all_kinds_at_once.timeline")
    rep = classify_paradoxes(data)
    assert set(rep["counts"]) == {"time-travel causal loop", "ordinary causal loop", "chronology violation",
                                  "grandfather paradox", "double presence"}
    sc = classify_paradoxes(data, "allow-consistent-loops")
    assert "time-travel causal loop" not in sc["counts"] and len(sc["allowed_loops"]) == 1
    best = repair_all(data)["repairs"][0]
    assert best["proven"] and best["consistent_after_repair"] and best["cost"] == 8.0


def test_dataset_kinds(scenarios):
    assert classify_paradoxes(scenarios["08_grandfather_logical_future"])["counts"] == {"grandfather paradox": 1}
    assert classify_paradoxes(scenarios["02_valid_time_travel"])["consistent"]
    assert classify_paradoxes(scenarios["05_invalid_chronology"])["counts"] == {"chronology violation": 1}


def _brute_force_cost(data, mode):
    """Cheapest set of allowed removals/disables after which no paradox of the mode is left."""
    _, _, variables, _ = build_cycle_repair_model(data)
    options = [(k, t, c) for k, t, c, ok in variables if ok]
    best = None
    for r in range(len(options) + 1):
        for subset in itertools.combinations(options, r):
            cost = sum(c for _, _, c in subset)
            if best is not None and cost >= best:
                continue
            if classify_paradoxes(apply_changes(data, [(k, t) for k, t, _ in subset]), mode)["consistent"]:
                best = cost
    return best


@pytest.mark.parametrize("mode", ["forbid-loops", "allow-consistent-loops"])
def test_unified_repair_equals_brute_force(mode):
    rng = random.Random(21)
    for _ in range(40):
        data = generate_random_timeline(rng.randint(3, 4), rng.randint(1, 2), rng=rng)
        ids = [e["id"] for e in data["events"]]
        for e in data["events"]:                         # add places and people so double presence can occur
            e["location"] = rng.choice(["Peja", "Prizren"]); e["entities"] = [rng.choice(["P", "Q"])]
            e["timestamp"] = rng.choice([1900, 1910])
        if rng.random() < 0.5:
            a, b = rng.sample(ids, 2)
            data["constraints"] = [{"type": "excludes", "if_active": a, "excludes": b}]
        expected = _brute_force_cost(data, mode)
        got = repair_all(data, mode)["repairs"]
        assert got and got[0]["proven"] and abs(got[0]["cost"] - expected) < 1e-9


def test_notation_errors_have_line_numbers():
    with pytest.raises(NotationError, match="line 2"):
        parse_notation("@1900 E1\nnonsense here")
    with pytest.raises(NotationError, match="never declared"):
        parse_notation("@1900 E1\nE1 => E5")
