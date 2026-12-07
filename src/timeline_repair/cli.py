"""Command line tool.

    timeline-repair data/scenarios/00_course_example.timeline
    timeline-repair data/scenarios/09_all_kinds_at_once.timeline --top 3
    timeline-repair data/scenarios/03_simple_paradox.json --loops allow-consistent
    timeline-repair data/scenarios/07_synthetic_cycle_100.json --save-report report.json
    timeline-repair --tour                       (every bundled scenario in one overview table)

(Without installing: python -m timeline_repair.cli ... with PYTHONPATH=src)
"""
import argparse
import json
import time
from pathlib import Path

from .paradox_types import MODES, classify_paradoxes, print_classified_report, repair_all
from .notation import load_timeline, NotationError
from .ilp_v3 import ilp_cycle_repair_v3

SCENARIO_DIR = Path(__file__).resolve().parents[2] / "data" / "scenarios"
LARGE_TIMELINE = 150      # loop-only timelines above this size use ILP v3 (certified UB / LB / gap)


def _describe(change):
    kind, target = change
    if kind == "remove_event":
        return f"drop event {target}"
    return f"cut link {target[0]} -> {target[1]}"


def analyse(data, mode="forbid-loops", alternatives=1, time_limit=60.0, verbose=True):
    t0 = time.perf_counter()
    report = classify_paradoxes(data, mode)
    if verbose:
        print_classified_report(report)
    out = {"name": report["name"], "mode": mode, "consistent": report["consistent"],
           "paradoxes": report["paradoxes"], "allowed_loops": report["allowed_loops"]}
    if report["consistent"]:
        out["repairs"] = []
    else:
        only_loops = all(p["type"] in ("time-travel causal loop", "ordinary causal loop") for p in report["paradoxes"])
        if mode == "forbid-loops" and only_loops and len(data["events"]) > LARGE_TIMELINE:
            r = ilp_cycle_repair_v3(data, time_limit=time_limit)
            out["repairs"] = [{"rank": 1, "cost": r["UB"], "changes": r["changes"], "proven": r["optimality_proven"]}]
            out["certificate"] = {"UB": r["UB"], "LB": r["LB"], "gap_percent": r["gap_percent"]}
        else:
            res = repair_all(data, mode, k=max(1, alternatives), time_limit=time_limit)
            out["repairs"] = res["repairs"]
            if not res["repairs"]:
                out["note"] = "no permitted repair exists: some finding has no priced fix"
        if verbose:
            if out.get("note"):
                print("\n" + out["note"])
            for r in out["repairs"]:
                if not r["proven"]:
                    tag = "best found so far"
                elif r["rank"] == 1:
                    tag = "proven lowest price"
                else:
                    tag = "proven: no cheaper alternative was skipped"
                print(f"\nRepair #{r['rank']}: price {r['cost']:g} ({tag})")
                for ch in r["changes"]:
                    print("   ", _describe(ch))
            if "certificate" in out:
                c = out["certificate"]
                print(f"Certificate: UB {c['UB']:g}, LB {c['LB']:g}, gap {c['gap_percent']:.2f}%")
    out["time_s"] = round(time.perf_counter() - t0, 3)
    return out


def tour():
    files = sorted(list(SCENARIO_DIR.glob("*.json")) + list(SCENARIO_DIR.glob("*.timeline")))
    print(f"{'scenario':32s} {'findings (loops forbidden)':44s} {'price':>5s}  {'price (consistent loops allowed)':>32s}")
    for f in files:
        data = load_timeline(f)
        a = analyse(data, "forbid-loops", verbose=False)
        b = analyse(data, "allow-consistent-loops", verbose=False)
        kinds = {}
        for p in a["paradoxes"]:
            kinds[p["type"]] = kinds.get(p["type"], 0) + 1
        text = ", ".join(f"{v} {k}" for k, v in kinds.items()) or "consistent"
        cost = lambda r: f"{r['repairs'][0]['cost']:g}" if r["repairs"] else "0"
        print(f"{f.name[:32]:32s} {text[:44]:44s} {cost(a):>5s}  {cost(b):>32s}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Find time-travel paradoxes and repair the timeline at the lowest proven price.")
    parser.add_argument("timeline", nargs="?", help="timeline file: .json (dataset format) or .timeline (notation)")
    parser.add_argument("--loops", choices=["forbid", "allow-consistent"], default="forbid",
                        help="forbid: every causal loop is a paradox; allow-consistent: a time-travel loop that "
                             "contradicts nothing is accepted")
    parser.add_argument("--top", type=int, default=1, metavar="K", help="list the K cheapest repairs")
    parser.add_argument("--time-limit", type=float, default=60.0, help="seconds for the optimiser")
    parser.add_argument("--save-report", metavar="FILE", help="write the full report as JSON")
    parser.add_argument("--tour", action="store_true", help="overview of every bundled scenario")
    args = parser.parse_args(argv)

    if args.tour:
        tour()
        return 0
    if not args.timeline:
        parser.error("give a timeline file, or --tour")
    try:
        data = load_timeline(args.timeline)
    except (OSError, NotationError, json.JSONDecodeError) as exc:
        parser.error(f"cannot read {args.timeline}: {exc}")
    mode = "forbid-loops" if args.loops == "forbid" else "allow-consistent-loops"
    out = analyse(data, mode, args.top, args.time_limit)
    if args.save_report:
        with open(args.save_report, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, default=str)
        print(f"\nReport written to {args.save_report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
