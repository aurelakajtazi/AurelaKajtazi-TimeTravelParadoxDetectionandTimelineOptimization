"""Command line: python -m timeline_repair.cli data/scenarios/04_two_paradoxes.json"""
import argparse
import json

from .alternatives import paradox_report, print_paradox_report, k_best_alternative_timelines
from .ilp_v3 import ilp_cycle_repair_v3


def main(argv=None):
    parser = argparse.ArgumentParser(description="Detect time-travel paradoxes and repair the timeline.")
    parser.add_argument("scenario", help="timeline JSON file (see data/scenarios)")
    parser.add_argument("--time-limit", type=float, default=60.0, help="seconds for the repair ILP")
    parser.add_argument("--alternatives", type=int, default=3, help="max alternative timelines (0 = none)")
    args = parser.parse_args(argv)

    with open(args.scenario, "r", encoding="utf-8") as f:
        data = json.load(f)

    report = paradox_report(data)
    print_paradox_report(report)
    if report["consistent"]:
        return 0

    result = ilp_cycle_repair_v3(data, time_limit=args.time_limit)
    print(f"\nMinimum-cost repair (cycle model): cost {result['UB']:g}, lower bound {result['LB']:g}, "
          f"gap {result['gap_percent']:.2f}%, proven optimal: {result['optimality_proven']}")
    for kind, target in result["changes"]:
        print(f"  {kind.replace('_', ' ')}: {target}")

    if args.alternatives > 0:
        alt = k_best_alternative_timelines(data, k=args.alternatives)
        print(f"\n{len(alt['alternatives'])} cheapest alternative timelines:")
        for a in alt["alternatives"]:
            print(f"  #{a['rank']} cost {a['cost']:g} proven {a['proven']}: {a['changes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
