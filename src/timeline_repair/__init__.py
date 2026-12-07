"""Time-travel paradox detection and minimum-cost timeline repair.

Main entry points
-----------------
paradox_report(data)                    detect paradoxes, events involved, responsible dependency
ilp_cycle_repair_v3(data, time_limit)   minimum-cost repair with certified UB / LB / gap
strict_ilp_repair(data, time_limit)     exact repair in the full strict model
k_best_alternative_timelines(data, k)   the k cheapest different repaired timelines (proven)
create_branch_timeline(data, changes)   keep a disabled time travel as a new branch timeline
detect_large(timeline)                  linear-time detection for millions of events
classify_paradoxes(data, mode)          kinds of paradox (grandfather, time-travel loop, ordinary loop, chronology, double presence)
repair_all(data, mode, k)               one exact repair for every kind (k cheapest, proven)
load_timeline(path)                     read .json or the .timeline notation
"""
from .model import build_cycle_repair_model, residual_graph
from .ilp_v1 import ilp_cycle_repair
from .ilp_v2 import ilp_cycle_repair_v2
from .ilp_v3 import ilp_cycle_repair_v3
from .strict_model import validate_solution, exhaustive_declarative_repair
from .strict_ilp import strict_ilp_repair
from .alternatives import (paradox_report, print_paradox_report, k_best_alternative_timelines,
                           create_branch_timeline, validate_repair_sequence)
from .detection import generate_large_timeline, detect_large, iterative_tarjan_scc
from .paradox_types import classify_paradoxes, repair_all, double_presence, MODES
from .notation import load_timeline, parse_notation

__version__ = "1.1.0"
__all__ = [name for name in dir() if not name.startswith("_")]
