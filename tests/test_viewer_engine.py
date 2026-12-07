"""The browser engine (docs/viewer/engine.js) must agree with the Python solver."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from timeline_repair import classify_paradoxes, repair_all, load_timeline
from timeline_repair.viewer_build import _timeline
from timeline_repair.generators import generate_random_timeline

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "docs" / "viewer" / "engine.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]);
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = cases.map(c => {
  const tl = c.text ? E.parseNotation(c.text) : c.tl;
  const rep = E.classify(tl, c.policy), r = E.repair(tl, c.policy);
  const counts = {}; rep.findings.forEach(f => counts[f.kind] = (counts[f.kind] || 0) + 1);
  return {counts, price: r.found ? r.price : null, proven: r.proven};
});
process.stdout.write(JSON.stringify(out));
"""


def run_engine(cases):
    res = subprocess.run([NODE, "-e", RUNNER, str(ENGINE)], input=json.dumps(cases),
                         capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def python_answer(data, policy):
    rep = classify_paradoxes(data, policy)
    best = repair_all(data, policy)["repairs"]
    return rep["counts"], (best[0]["cost"] if best else None)


def test_engine_matches_python_on_scenarios():
    cases, expected = [], []
    for f in sorted((ROOT / "data" / "scenarios").iterdir()):
        if f.suffix not in (".json", ".timeline"):
            continue
        data = load_timeline(f)
        for policy in ("forbid-loops", "allow-consistent-loops"):
            if f.suffix == ".timeline":
                cases.append({"text": f.read_text(encoding="utf-8"), "policy": policy})
            else:
                cases.append({"tl": _timeline(data), "policy": policy})
            expected.append(python_answer(data, policy))
    for got, (counts, price) in zip(run_engine(cases), expected):
        assert got["counts"] == counts
        assert got["proven"] and abs((got["price"] or 0) - (price or 0)) < 1e-9


def test_engine_matches_python_on_random_timelines():
    rng = random.Random(33)
    cases, expected = [], []
    for _ in range(150):
        data = generate_random_timeline(rng.randint(3, 6), rng.randint(1, 4), rng=rng)
        for e in data["events"]:
            e["location"] = rng.choice(["Peja", "Prizren"]); e["entities"] = [rng.choice(["P", "Q"])]
            e["timestamp"] = rng.choice([1900, 1910, 1920])
            e["removable"] = rng.random() < 0.8
        for d in data["dependencies"]:
            d["can_disable"] = rng.random() < 0.8
        if rng.random() < 0.5:
            a, b = rng.sample([e["id"] for e in data["events"]], 2)
            data["constraints"] = [{"type": "excludes", "if_active": a, "excludes": b}]
        policy = rng.choice(["forbid-loops", "allow-consistent-loops"])
        cases.append({"tl": _timeline(data), "policy": policy})
        expected.append(python_answer(data, policy))
    for got, (counts, price) in zip(run_engine(cases), expected):
        assert got["counts"] == counts
        assert got["price"] == price or abs(got["price"] - price) < 1e-9
