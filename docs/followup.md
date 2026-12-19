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
