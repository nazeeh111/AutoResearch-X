# What finishes by the same deadline?

The [primary comparison](protocol.md) is at equal training work. Larger
configurations can cost more per epoch. We added this retrospective
sensitivity analysis after observing the primary outcomes, with the
original policy decisions and orders unchanged.

For each LCBench task, the deadline is 7.5 times the mean logged runtime
of its 80 reserved reference configurations through epoch 50. This is
the original 375 epochs translated into local time at the reference rate.
Use the same deadline for every policy on that task. Also check half and
twice that deadline. The [reference bill](results/historical.json) is
separate from a campaign and is common to all arms.

First pay the entire screen with logged cumulative prices. In the
original selection order, pay each remaining runtime through epoch 50,
deducting the prefix already purchased. A partial run earns no credit,
and an unfinished first run cannot be skipped to reach a faster second
one. Count discoveries from completed runs only. Time to the first
qualifier is censored at the deadline. Charge the full reservation,
including idle time, even if all jobs finish sooner. The assumption
is serial service on the logged training clock. Actual controller
processing on the replay machine has a separate cost.

The [implementation](clock_budget.py) replays 28 frozen policies. We
report all 81 differences from exchange across the three caps with a
common 95% band. Resample whole tasks 20,000 times with seed 85071 and
use the maximum absolute centered difference over all contrasts. The
[table](results/deadlines.json) includes completion, the chance of at
least one hit and restricted time. A retrospective comparison can show
sensitivity to pricing. It cannot predict how a separately optimized
deadline policy would perform.
