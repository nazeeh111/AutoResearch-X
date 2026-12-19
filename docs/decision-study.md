# Testing one decision at a time

The main comparison changes the whole policy. This diagnostic asks a narrower question. What happens when a single decision can use earlier evidence, after exactly the same observations?

Use the analytic [crossing-curve simulator](../arx/tasks.py), one prior bank, a seeded uniform proposer, 64 blocks, 12 decisions per block and master seed 177044. The development smoke test used a separate seed, 177043. No neural metrics enter this diagnostic. The outcome is terminal confirmation, not the accuracy of a judge that saw the answer.

1. Generate the observed prefix under the scheduler with the old bank hidden. At each position, consider the next move with that bank visible, hidden or randomly reassigned to recipes. Pair the short and longer observations when permuting. Use identical proposal random numbers at the same position.
2. After this one intervention, hide the bank again. Continue from the new prefix with the same scheduler, new development outcomes and the same remaining number of slots. A fourth variant suppresses only a branch stop when recall triggered one, keeping the current move intact.
3. Freeze every path digest, nomination and scored development prefix before running any diagnostic test. Score distinct nominations on fresh, matched seeds, using the same pair whenever a counterfactual selects the same recipe in that block. Identical controls are computed once. Record both the raw mean gain of the nomination and the gain retained after the decision rule.
4. Count changes and their benefit or harm. Stratify by the action chosen with recall. The stop row overlaps other rows. Average within each block before resampling blocks for the raw contrast. Block counts can vary by action. Differences between action strata reflect selection as well as action type. Treat the interventions as local to this simulator.

Each full simulated path is allocated the same number of development and test updates, scoring events and proposal slots. A slot can fund a new edit, a replication or one interval of continued training. The flat simulated allocation abstracts away the real latency of the controller. The release includes actual computation time for generating the paired diagnostic as a whole. It makes no inference about dollar savings.

```sh
python3 scripts/interventions.py evidence/interventions --blocks 64 --seed 177044 --verify
```
