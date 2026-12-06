"""Paradox report, k best alternatives (vs brute force) and branching."""
import random

from timeline_repair import (paradox_report, k_best_alternative_timelines, create_branch_timeline,
                             validate_repair_sequence)
from timeline_repair.exhaustive import exhaustive_minimal_repairs
from timeline_repair.generators import generate_random_timeline, generate_planted_timeline


def test_k_best_equals_exhaustive():
    rng = random.Random(7)
    for _ in range(100):
        data = generate_random_timeline(rng.randint(3, 5), rng.randint(1, 3), rng=rng)
        expected = exhaustive_minimal_repairs(data)[:5]
        got = [a["cost"] for a in k_best_alternative_timelines(data, k=5)["alternatives"]]
        assert [round(c, 6) for c in got] == [round(c, 6) for c in expected]


def test_dataset_reports(scenarios):
    expected_loops = {"01_valid_chain": 0, "02_valid_time_travel": 0, "03_simple_paradox": 1,
                      "04_two_paradoxes": 2, "06_synthetic_dag_50": 0, "07_synthetic_cycle_100": 1}
    for name, loops in expected_loops.items():
        assert len(paradox_report(scenarios[name])["causal_paradoxes"]) == loops
    resp = {p["responsible_dependency"] for p in paradox_report(scenarios["04_two_paradoxes"])["causal_paradoxes"]}
    assert resp == {("C", "A"), ("F", "D")}
    assert paradox_report(scenarios["05_invalid_chronology"])["chronology_violations"]
    assert paradox_report(scenarios["08_grandfather_logical_future"])["logical_contradictions"]


def test_planted_detection_is_exact():
    rng = random.Random(9)
    for _ in range(300):
        data, truth = generate_planted_timeline(rng)
        rep = paradox_report(data)
        assert {p["responsible_dependency"] for p in rep["causal_paradoxes"]} == truth["loops"]
        assert {c["dependency"] for c in rep["chronology_violations"]} == truth["chronology"]
        assert {tuple(c["events_involved"]) for c in rep["logical_contradictions"]} == truth["logical"]


def test_branching_and_sequence(scenarios):
    data = scenarios["04_two_paradoxes"]
    best = k_best_alternative_timelines(data, k=1)["alternatives"][0]
    branch = create_branch_timeline(data, best["changes"])
    assert branch["multiverse_consistent"]
    steps = validate_repair_sequence(data, best["changes"])
    assert steps[0][1] == 2 and steps[-1][1] == 0
