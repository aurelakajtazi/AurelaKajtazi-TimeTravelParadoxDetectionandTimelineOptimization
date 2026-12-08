# Limitations (stated honestly)

1. **Not every instance is proven optimal.** On the densest 500-event benchmark (hard_n500_d3_s1) the
   best certified bounds after about 90 s are UB 401 and LB 359, a gap of 10.5% (Kaggle Version 15). In the same run
   the 300-event instance was proven optimal (UB = LB = 235); in other runs its gap was at most about 1.3%.
   Every instance up to 200 events is proven optimal.
   A supplementary experiment with longer runs (cycle-pool ILP in HiGHS, branch-and-cut in SCIP) narrows this
   instance to UB 390, LB 386, gap 1.03% ([experiments/n500_extended](../experiments/n500_extended/README.md)).
   Its exact optimum is still not proven.
2. **Results with a time limit vary between runs.** HiGHS stops at a different point depending on machine
   speed and load, so UB, LB and gap can differ slightly between runs. The bounds are always valid.
3. **Memory** is measured with `tracemalloc`. It counts Python memory only, not the memory that the HiGHS
   solver uses inside its C++ code.
4. **Synthetic data.** The scenarios and benchmarks are constructed test cases, not real history. The
   detection accuracy of 100% (F1 = 1.0) holds for planted paradoxes of the three modelled types. It does
   not mean the method recognises paradox types that are outside the model.
5. **Model scope.**
   - Logical contradictions are only of the type "p excludes q".
   - The cycle model does not allow two parallel dependencies with the same source and target.
   - Whether blocking a time travel may erase a non-removable event is a modelling choice
     (`BLOCKING_MAY_ERASE_NON_REMOVABLE`, default `False`). Both rules are tested.
6. **Alternative timelines** are computed in the cycle-repair model (remove / disable). Repairs that only
   add changes to an earlier repair are excluded on purpose, because they cost more and fix nothing new.
   When several repairs have the same cost, their order is arbitrary.
7. **Branching** is a way to represent a repair (the disabled time travel continues in a new timeline).
   It is not a separate operation with its own cost in the optimisation.
8. **Strict ILP** uses big-M constraints for chronology. It is verified against exhaustive search on small
   instances and proven optimal on the 12 benchmark instances (up to 500 events), but it is not tested beyond that size.
