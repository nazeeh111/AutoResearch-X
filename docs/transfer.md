# A second transfer check

This additional study was specified after the first search block and before any byte-study confirmation score. It uses every block-zero nomination plus the unchanged recipe, irrespective of development score or subsequent decision. No nomination can be swapped for a later block. Only a recipe is transferred. Training starts from scratch.

The input is Jane Austen's *Pride and Prejudice* from [GITenberg](https://github.com/GITenberg/Pride-and-Prejudice_1342/tree/81db45c9c48c592f0b77f01fc59e677ad0a5634e), the UTF-8 text blob `20c3737a33af2501e4c0597285ad630ef42e8e46`. The [Project Gutenberg catalog](https://www.gutenberg.org/ebooks/1342) lists the book as public domain in the United States. The text is not redistributed. The additional worker reads this corpus only after every nomination is sealed. Ranges in bytes are [12000, 512000) for training, [512000, 580000) for diagnostics and [580000, 690000) for the one final measurement. The outer margins omit edition boilerplate.

Train a three-block, width-64 byte decoder with context 64 and four examples per update. Apply the same absolute-schedule formula with horizon 512 instead of 192. Measure development loss every 32 steps and score 8,192 reserved targets per seed at the end. Use exactly five fresh starts per recipe and deterministic execution order within each seed. Share baseline scores and identical recipes across methods. The maximum is 40 fits, 20,480 updates and four active CPU hours. There is no model proposal stage. Report any incomplete fits as such. A source recipe passes this additional test only if all five loss gains exceed 0.003 bits per byte. This is a stress test on one block. It cannot change the recorded two-setting decision or justify a claim about all tasks.

All parameters, seeds, source identity and recipes are written in a separate freeze before loading the text. An interrupted process resumes from verified optimizer state. Costs for this check are additional to the primary comparison.

## Measurements

All [40 fits](../evidence/novel/fits.json) completed in 9,252.4 active seconds, about 2.57 hours. The larger decoder scored 327,680 test targets in total. The unit is bits per byte. A positive gain favors the proposed recipe over the new baseline. The smallest paired gain determines the pass.

| First-block recipe | Mean loss | Mean gain | Smallest gain | Pass on the book |
| --- | ---: | ---: | ---: | --- |
| Baseline | 2.91839 | — | — | — |
| Greedy | 2.83025 | +0.08814 | +0.04788 | Yes |
| Tuned Parzen | 2.80980 | +0.10859 | +0.06900 | Yes |
| OpenEvolve archive | 2.83159 | +0.08680 | +0.04680 | Yes |
| Fixed | 2.90730 | +0.01109 | −0.06274 | No |
| Recall only | 2.88379 | +0.03460 | −0.01723 | No |
| Schedule only | 2.91984 | −0.00144 | −0.05151 | No |
| Joint | 2.84918 | +0.06921 | +0.03971 | Yes |

Three of the four first-block recipes promoted in the original byte study passed again. The recall-only choice still improved the mean but lost on one of five seeds. The Parzen choice achieved the best mean on the book. Its original confirmation stopped in a [storage outage](storage.md), so its cross-corpus result cannot count as an original promotion.

These are paired results for seven specific recipes and one book. A new architecture, longer schedule and new text all changed together. These data do not establish how often a policy will transfer to future workloads.

```sh
python3 scripts/transfer.py evidence/bytes evidence/novel --verify
python3 scripts/transfer.py evidence/bytes runs/novel
```

The first command checks the [recorded gains](../evidence/novel/summary.json) against the frozen choices. The second starts a new run or resumes it in the same directory, using the pinned training dependencies. See the [checkpoint instructions](checkpoints.md#additional-selection-and-transfer-runs) for independent scoring.
