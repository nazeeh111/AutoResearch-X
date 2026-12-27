# Testing one decision at a time

The main comparison changes the whole policy. This diagnostic asks a narrower question. What happens when a single decision can use earlier evidence, after exactly the same observations?

Use the analytic [crossing-curve simulator](../arx/tasks.py), one prior bank, a seeded uniform proposer, 64 blocks, 12 decisions per block and master seed 177044. The development smoke test used a separate seed, 177043. No neural metrics enter this diagnostic. The outcome is terminal confirmation, not the accuracy of a judge that saw the answer.

1. Generate the observed prefix under the scheduler with the old bank hidden. At each position, consider the next move with that bank visible, hidden or randomly reassigned to recipes. Pair the short and longer observations when permuting. Use identical proposal random numbers at the same position.
2. After this one intervention, hide the bank again. Continue from the new prefix with the same scheduler, new development outcomes and the same remaining number of slots. A fourth variant suppresses only a branch stop when recall triggered one, keeping the current move intact.
3. Freeze every path digest, nomination and scored development prefix before running any diagnostic test. Score distinct nominations on fresh, matched seeds, using the same pair whenever a counterfactual selects the same recipe in that block. Identical controls are computed once. Record both the raw mean gain of the nomination and the gain retained after the decision rule.
4. Count changes and their benefit or harm. Stratify by the action chosen with recall. The stop row overlaps other rows. Average within each block before resampling blocks for the raw contrast. Block counts can vary by action. Differences between action strata reflect selection as well as action type. Treat the interventions as local to this simulator.

Each full simulated path is allocated the same number of development and test updates, scoring events and proposal slots. A slot can fund a new edit, a replication or one interval of continued training. The flat simulated allocation abstracts away the real latency of the controller. The release includes actual computation time for generating the paired diagnostic as a whole. It makes no inference about dollar savings.

```sh
python3 scripts/replay_interventions.py
python3 scripts/actions.py --verify
```

The first command works offline in a shallow checkout. It reads the
[archived controller and simulator](../evidence/interventions/controller.zip)
from [revision f4e978b](https://github.com/nazeeh111/AutoResearch-X/tree/f4e978b580175aeec3b52deb44ab2bf50535b9d4).
Before starting an isolated interpreter it checks the revision, the license
and the original digest over all 27 source and configuration files. It then
checks the 64 paths, alternatives at each step and final scores against
the original seal. The second command checks the aggregate counts, including
the [byte-model interventions](readout.md).

To regenerate the ZIP from a checkout that includes the original commit,
run the following from the repository root. The digest covers the source
bytes, so ZIP compression settings can differ.

```sh
git --no-replace-objects archive --format=zip --output=controller.zip \
  f4e978b580175aeec3b52deb44ab2bf50535b9d4 -- LICENSE \
  ':(glob)arx/*.py' ':(glob)examples/simulator/*.json' scripts/interventions.py
```

## A next move and a branch stop are different decisions

One simulated decision comprises the next experiment and the set of branches to stop. The next experiment is defined by the action, parent and recipe. In the [original totals](../evidence/interventions/outcomes.json), the field `moves_changed` counts changes to either part. The [separated counts](../evidence/analysis/actions.json) keep those original totals intact.

| Outcome when revealing earlier trajectories | Positions |
| --- | ---: |
| Different experiment, same stop set | 348 |
| Same experiment, different stop set | 41 |
| Both changed | 57 |
| Neither changed | 322 |

The next experiment changed at 405 of 768 positions. At 446 positions at least one part of the decision changed. The final nomination changed at 195. After confirmation, 26 outcomes improved, 30 worsened and 712 tied. In the separate stop-suppression check all 357 interventions preserved the next experiment. Suppression affected the final nomination in 18 cases. The comparison between retaining and suppressing the stop favored the former four times and the latter four times.
