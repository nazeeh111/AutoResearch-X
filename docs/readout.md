# When does prior evidence change the decision?

Two diagnostics isolate when earlier experiments enter the process. We specified these after observing the original development trajectories, before any final text jobs. Neither changes the primary nominations. The measurements use the same decoder, Git input, pilot and seeds as the [primary comparison](protocol.md).

## Reconsider one move

```sh
python3 -m arx ablate evidence/bytes
python3 -m arx ablate evidence/bytes --details
python3 -m arx ablate evidence/bytes --refine --details
```

The command also works on a frozen, unfinished study. In Python, use `arx.ablate(path, details=True)`. Include a pilot bank and at least one control policy, `schedule` or `fixed`. The command verifies the commitment to the search history. It requires no model file, data or network access.

For every slot in a control campaign, hold the prefix, random seed and remaining budget fixed. Recompute what the same scheduler would propose with the pilot visible. Count changes in action type, parent, planned stops and input to the agent separately. A *move* includes the action, parent trial and selected recipe. A changed stop can leave that move unchanged. The next slot always starts from the observed control prefix. A stop counter records a change in the set of stopped recipes, including a different recipe being stopped.

The seeded ranker uses only the step and seed. The model ranker also depends on the prompt. Reuse its logits only when both the prompt and the alternatives match. A forced extension or replication uses the parent's recipe. In the [original analysis](../evidence/readout/choices.json), an unavailable ranking left the recipe unknown. That gave bounds of 39 to 49 changes on adaptive paths and 24 to 53 on fixed paths.

The additional `--refine` check enumerates every allowed index for each of the 39 missing responses. It treats an already visited recipe as a replication from its first occurrence, as the controller would. If no possible move equals the observed one, we know the move changed even though we cannot name the actual replacement. Conversely, when both equality and difference remain possible, the result remains unresolved. This uses the same frozen development prefixes with no new calls. In Python use `arx.refine_moves(path, details=True)`.

| Control and action | Slots | Fully known alternatives | Changed among known | Additional proven changes | Total changed | Stop set changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive, explore | 18 | 15 | 13 | 3 | 16 | 1 |
| Adaptive, branch | 25 | 19 | 13 | 6 | 19 | 4 |
| Adaptive, extend | 18 | 18 | 7 | 0 | 7 | 2 |
| Adaptive, replicate | 11 | 10 | 6 | 1 | 7 | 2 |
| Fixed, explore | 24 | 14 | 11 | 10 | 21 | 0 |
| Fixed, branch | 48 | 29 | 13 | 19 | 32 | 0 |

The [refined counts](../evidence/analysis/actions.json) show changes in 49 of 72 adaptive moves and 53 of 72 fixed moves. The prior switched which model to continue in seven of 18 extensions. Changes in which branches stop are counted separately and may overlap. Neither calculation identifies the quality of unmeasured alternatives. The [simulator study](decision-study.md) separately follows the rest of the path.

## Change the final selection alone

After all search slots, turn on retrieval for the terminal selection rule, with no earlier decision changed. Use the pilot estimate corrected by the observed short score from the same recipe. On adaptive paths all nominations still have the same measured extension scores and the same excluded branches. No adaptive finalist changed. On fixed paths four of the six finalists changed. [All six nominations](../evidence/readout/freeze.json), including the two unchanged ones, are committed for an additional test.

| Fixed control | Original trial | Reranked trial |
| --- | --- | --- |
| Block 1 | s010 | s011 |
| Block 2 | s013 | s013 |
| Block 3 | s013 | s012 |
| Block 4 | s011 | s012 |
| Block 5 | s013 | s013 |
| Block 6 | s012 | s007 |

Every alternative gets the same two-setting confirmation as its original. Refit both roles at 192 updates on the same five seeds per setting, starting from update zero. Reuse no weights. Run blocks in order using one local CPU trainer. Fit at most 120 jobs. Each 3,600 s ceiling includes the observed control search, its one-sixth share of the pilot, the new ranking and the additional confirmation. The original and alternative share their search costs. No extra proposal call is allowed. Report additional resource consumption separately so the pilot and control searches are counted only once in the global study. Timing of the offline diagnostic includes development replay. It is recorded separately from the time needed just to rerank.

Compare raw gains and retained gains within each block, including zero changes. Include all scheduled blocks in the failure counts. For each metric report the mean of the available paired changes and its descriptive block bootstrap interval. Verify the baseline scores and the unchanged alternatives against their original counterparts to within 0.000001 bits per byte. Disagreement invalidates the paired analysis. Changed scientific outcomes cannot overwrite the primary decisions.

The published study supports offline verification and an independent training run in the pinned environment.

```sh
python3 scripts/readout.py evidence/bytes evidence/readout --verify
python3 scripts/readout_results.py --verify
mkdir -p runs/readout
cp evidence/readout/{study,freeze,timing,choices}.json runs/readout/
python3 scripts/readout.py evidence/bytes runs/readout --confirm --data work/data
```

Use a new output directory for the copy. Resume with the last command only. This is a named diagnostic tied to the published primary freeze. Timings and the new ledger heads will differ. For other studies, the general-purpose command is `arx ablate`.

## What changed after confirmation

Revealing the pilot only for the last choice changed four of the six fixed nominations. Five comparisons reached a complete decision on both paths. The sixth stopped in the [storage interruption](storage.md). It contributes no estimated difference.

| Reranked minus original gain | Mean change in bits per byte | 95% block interval |
| --- | ---: | ---: |
| Raw nominated change | −0.00515 | [−0.02776, +0.01251] |
| Change after applying the promotion rule | −0.00378 | [−0.04644, +0.03530] |

A positive change would favor the reranked path. One deployed result improved, two worsened and two tied. All 70 roles that should repeat an identical calculation did so exactly. See the [per-block calculations](../evidence/analysis/readout.json) and [fresh role measurements](../evidence/readout/traces/).

By comparison, giving the fixed search access to the bank throughout the campaign increased mean retained gain by 0.04284 bits per byte across six paired blocks. The [whole-policy comparison](../evidence/analysis/bytes.json) lets the prior change which recipes get tried. The two comparisons have different samples and paths. Their difference cannot identify the effect of any particular earlier action.
