# A failed dispatch and a separate comparison

The primary byte study lost its controller while trial `s012` of `r005-tpe` was waiting for a local model ranking. The last committed effect was `s011`. The recovery check found a valid proposal intent, the expected ledger head, an unlocked study and no returned ranking. The controller did not reissue that request. It recorded a timeout, stopped that arm without a nomination and retained the baseline. No held-out performance or target time is assigned to the failed campaign.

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
