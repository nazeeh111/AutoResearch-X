# A failed dispatch and a separate comparison

The primary byte study lost its controller while trial `s012` of `r005-tpe` was waiting for a local model ranking. After two baseline runs and ten completed proposals through `s011`, the eleventh ranking request did not return. The twelfth slot was never started. The recovery check found a valid proposal intent, the expected ledger head, an unlocked study and no returned ranking. The controller did not reissue that request. It recorded a timeout, stopped that arm without a nomination and retained the baseline. No held-out performance or target time is assigned to the failed campaign.

The original measurement version charges the entire interval since the last durable intent during recovery. The 3,525.15 seconds assigned to the unresolved request include the gap between sessions. They are an accounting charge, not a measurement of active model inference or a hardware bill. Completed work before the request remained within the search allowance. The original log is preserved including this outlying charge. There is no imputed token count for the missing response. The current controller caps recovered time at the remaining authorization and records deadline overruns separately.

## Additional protocol

The [incident and registration](../evidence/followup-plan.json) were recorded before any final score for the byte study. Leave all six original blocks intact. Report each matched comparison only where both methods finished, with misses included in target hit denominators. Also report the subset of fully observed blocks.

Run one additional paired block of all seven policies at seed 41322 with the same Git input, hardware, local model, trial limits, fixed target, horizons and per-arm ceilings. The new block uses a newly generated development bank and the corrected version 3 population adapter. Each policy bears its whole bank cost for a standalone comparison because this block has only one repetition. This changes more than one factor. Keep it separate from the primary estimates. Do not use it to fill the missing Parzen result.

Freeze every byte nomination, including the additional block, before running any confirmation on the shared text. The original cross-corpus test still uses only the first primary block. For CPU confirmation, separate processes may execute distinct blocks concurrently. A single trainer uses one thread, each arm has one ledger writer and the prescribed order within every block is unchanged. Charge all worker time even when it overlaps.

```sh
./reproduce fresh bytes --followup --freeze-only
./reproduce fresh bytes --followup
```

These commands concern only the extra block. For a new research claim, wait for every search sharing the holdout to finish before the second command.

## Additional block, observed time limit

The follow-up Parzen arm returned all 12 model rankings, using 4,608 tokens. Its final trial, `s013`, had 41.1665 seconds left. Inference used 38.0546 seconds. The controller then exited with an operating-system permissions error while that training job was outstanding. Its saved intent bound the returned ranking to the last committed job. There was no saved partial step or measurement for the outstanding job. The available interval expired before recovery.

Recovery checked the lock, ledger head, job and ranking before closing the trial as a timeout. No ranking was requested again. The [receipt](../evidence/followup-timeout.json) binds the existing response and ledger. The ledger records the remaining allowance plus approximately 0.00009 seconds of deadline overrun and gives no credit for unobserved training. The baseline is retained without a final score. The two Parzen failures are distinct. The first had no returned model response, whereas the second did. Neither is replaced with a successful attempt.

## Pilot sensitivity

The [development screen](../evidence/advice.json) uses 12 distinct pilot recipes in each byte study. It holds out two recipes at a time and predicts their ordering after 64 updates. In both panels the uncorrected ordering at 32 updates agreed on 57 of 66 comparisons. The prior with a short-score residual reached 61 of 66 in the first panel and 57 of 66 in the second. On the second pilot, the prior alone reached 30 of 66.

The heuristic therefore suggested joint retrieval and scheduling in the primary study and scheduling alone in the follow-up. The 66 pairs share recipes. They are dependent, and these two small banks do not estimate performance on a new corpus. The recorded advice never changes which methods run. All assigned policies remain visible, including any that time out.

The scheduler-only and fixed policies also exhausted their search allowances in the follow-up block. The scheduler stopped during call 11, after 3,840 observed tokens in ten completed replies. The fixed policy stopped during call 10, after 3,456 observed tokens in nine completed replies. The last requests consumed 28.08 and 94.10 seconds of inference respectively. Neither returned a token count. Termination delays of 0.13 and 0.64 seconds are recorded as overruns. Both keep the baseline without a final score. The four eligible nominations are Greedy, Archive, Recall and Joint. There is no fully observed seven-policy contrast in this extra block.

## Incomplete confirmations

The follow-up archive method completed 19 of its 20 required long jobs. In `transfer-04-candidate` the controller encountered an operating-system permission error. Recovery verified the previous receipt, assigned role, seed and checkpoint. The authorized interval had expired. The last durable state was update 160 of 192. The terminal record includes 94.41 s of measured training and 7.38 s of development scoring, with the remaining interval charged as overhead. There was no returned final score. The study therefore keeps the baseline with no measured final quality or time to target for this campaign.

The [partial state](../evidence/partial-work/followup/r000-openevolve/progress.json) accounts for 40,960 training tokens and 10,240 development targets. Loading the tensor file and scoring development data again reproduced 3.4996685330 bits per byte. Treating this as a target hit would replace the protected criterion with a different measurement. These additional token counts appear in the cost table. Time was already charged in the log. Unobserved work between the saved update and the timeout is unknown.

The joint method also expired in the last job of the follow-up, this time without a process interruption. The last saved state was at update 160, with 64.51 seconds in training, 2.52 seconds in development scoring and 15.67 seconds of overhead in this job. The [checkpoint receipt](../evidence/partial-work/followup/r000-arx/progress.json) records 40,960 training tokens and a development score of 3.4945787826. Both partial scores reproduce from their saved states. Neither can establish that the held-out target was reached.

## Results for the additional block

| Policy | Last observed stage | Selected bits per byte | Time to target (s) |
| --- | --- | ---: | ---: |
| Greedy | Promoted | 3.42681 | 2,250.28 |
| Recall | Promoted | 3.43330 | 2,606.61 |
| Fixed | Search timeout | — | — |
| Schedule | Search timeout | — | — |
| Parzen | Search timeout | — | — |
| Joint | Last confirmation timed out | — | — |
| Archive | Last confirmation timed out | — | — |

Each standalone time includes the entire pilot cost. Only two of seven policies delivered a terminal score. Their order cannot establish a general advantage. A dash means there was no completed measurement and the incumbent remains selected. The two completed model searches used equal updates, training tokens, scoring reads and ranking calls. The [ledger totals](../evidence/analysis/followup.json) retain 14,800.00 s across all arms with the pilot counted once. The active-time estimate is 14,767.28 s after removing 32.72 s of recovered overhead. There were no external charges.

[All seven decisions](../evidence/followup/decisions.json) · [Campaign details](../evidence/analysis/followup.csv) · [Weight index](../evidence/weights/followup.json)

The standalone archive contains 48 distinct final states for the 78 finished jobs. A double-precision reduction from saved weights reproduced each score with a maximum absolute error below 10⁻¹⁵ bits per byte. This extra check took 121.05 seconds. Both partial states remain separate and never count toward an approval.

## Independent training check

After the [interrupted attempt](../evidence/interrupted-recheck/record.json), a new public checkout at [b466bcd](https://github.com/nazeeh111/AutoResearch-X/commit/b466bcd47268a8c375398fa1368cf7d233eeaada) started the 20 jobs again for `r000-memory`. This separate [complete verification](../evidence/rechecks/followup/r000-memory/readback.json) used 983,040 training tokens and took 886.04 seconds. Every final score, recorded point on the development curves and final state hash matched exactly. Both setting means met the target, at 3.43720 and 3.42940 bits per byte. The [patch](../evidence/followup/patches/r000-memory.patch) passed a clean application check. Neither verification changes the original comparison.

```sh
python3 -m arx replay evidence/followup --trace r000-memory
python3 -m arx verify-recheck evidence/followup r000-memory evidence/rechecks/followup/r000-memory
python3 -m arx recompute evidence/followup r000-memory --data work/data --out runs/repeat
```
