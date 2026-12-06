# Time Travel Paradox Detection and Timeline Optimization — Dataset

Synthetic / pedagogical test data for Design and Analysis of Algorithms. No real history is claimed.

## Phase 1
01 valid_chain: valid directed acyclic dependencies
02 valid_time_travel: travel to a past year DOES NOT alone cause a causal paradox
03 simple_paradox: one causal cycle
04 two_paradoxes: two separate cycles
05 invalid_chronology: an unjustified ordinary dependency against time ordering
06 synthetic_dag_50: a larger DAG
07 synthetic_cycle_100: a larger cyclic graph

## Phase 2
08 grandfather_logical_future: a logical contradiction despite a DAG; not covered by phase-1 structural detector.

## Schema
- events: {id, timestamp, location, entities, description, importance, remove_cost, modify_cost, delay_cost, removable}
- dependencies: directed causal arcs {source,target,kind,reason,active,can_disable,disable_cost}
- kind time_travel_causal permits a backward chronological edge, but a resulting cycle is still rejected under the initial "no causal loops" interpretation.
- time_travel_operations: narrative/action records corresponding to some arcs.
- constraints: reserved for rule-based logical contradictions and branching timelines.
- expected_structural_consistency: expected Phase-1 test outcome; Phase-2 constraints are deliberately not included.

Important model limitation: backward time movement does not imply a paradox. In this introductory model only mandatory causal cycles or unjustified backward ordinary causal links count. Future phases add logical constraints and alternative-world branching.
