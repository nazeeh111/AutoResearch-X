# When the storage volume filled

The shared volume ran out of space while checkpoints were being committed. The primary and reranking workers stopped with open job records. The ongoing independent verification of the follow-up also stopped. Later checks found no writers holding the study locks. The last committed job, the next assignment and every saved partial state were checked against the previous ledger head before resuming.

## Keep the original failures

The unobserved interval exceeded every affected campaign's remaining time. The measured controllers count that interval on recovery. Version 1 charges through the next reconciliation, so its ledger can exceed the nominal cap even though it dispatches no more work for that campaign. Version 3 caps the carried charge at the remaining authorization. The [accounting note](costs.md#a-missing-response) distinguishes the full debit from the active-time estimate. None of these intervals measures continuous computation.

| Experiment | Campaign | Interrupted job | Scored jobs before outage | Last saved update |
| --- | --- | --- | ---: | ---: |
| Primary | `r000-tpe` | `transfer-01-candidate` | 12 | 32 |
| Primary | `r001-arx` | `transfer-00-baseline` | 11 | 128 |
| Primary | `r002-tpe` | `transfer-01-candidate` | 12 | None |
| Selection only | `r005-fixed` | `final-04-baseline` | 9 | 128 |
| Independent follow-up verification | `r000-memory` | `transfer-04-baseline` | 18 | 128 |

The [first clean recheck](../evidence/interrupted-recheck/record.json) matched all 18 completed scores and all 18 final state hashes. Its partial state matches the first 128 updates of the original role. Run `python3 scripts/interrupted.py` to check that prefix. The reader requires both the recorded ledger and its exact relationship to the original follow-up study.

All four incomplete decision runs keep the original baseline. No score or target time is imputed for any of them. The interrupted verification was of an already measured result. It provides no new completed verdict. The partial states are separated from completed performance measurements.

## Fixed recovery comparison

The [supplemental registration](../evidence/outage/freeze.json) binds the four interrupted decisions to their original choices and exact failed ledger heads. It is a post-outage diagnostic. It was specified after seeing some outcomes. Its only purpose is to check the four missing results. It excludes ordinary timeouts and searches that never produced a nominee.

Repeat all 20 jobs per affected choice, in the original order, with the original five seed pairs and two settings. Start every training role from update zero. Keep the original input, method and architecture. Use one local CPU worker. No new proposal, ranking, tuning or change to any data partition is allowed. For each case, the independent measurement ceiling is 3,600 seconds less the original calibration share, original search time and any terminal reranking time. Count this new computation separately. Do not credit it to the original search or treat a diagnostic pass as a releasable patch.

Require the newly measured scores on all common roles to agree to an absolute or relative tolerance of 0.000001. Report exact matches and checkpoint equality separately. Apply the original 0.003 threshold to the complete diagnostic pairs and report the results alongside the original failures. The cases cannot enter the primary averages or fill holes in the common-block comparison.

```sh
python3 scripts/outage.py evidence/bytes --verify
python3 scripts/outage.py evidence/bytes --confirm --out runs/outage --data work/data
```

The first command checks the published diagnostic. The second repeats the work, requiring the pinned training environment and prepared data. Rerunning the second command verifies the existing progress before continuing.

## What the independent repetitions found

The [four repeats](../evidence/outage/summary.json) completed all 80 jobs in 5,165.87 additional seconds. All 44 earlier scores and all 44 checkpoint digests matched exactly. Each repeated recipe passed the ten-pair rule and reached 3.5 bits per byte in both settings. Positive gains below mean the candidate reduced loss.

| Interrupted choice | Matched prior jobs | Mean gain | Smallest gain | Additional seconds |
| --- | ---: | ---: | ---: | ---: |
| [Parzen, first block](../evidence/outage/traces/r000-tpe.json) | 12 | 0.09836 | 0.05702 | 895.75 |
| [Joint, second block](../evidence/outage/traces/r001-arx.json) | 11 | 0.13595 | 0.09697 | 1,396.42 |
| [Parzen, third block](../evidence/outage/traces/r002-tpe.json) | 12 | 0.09163 | 0.06733 | 1,639.55 |
| [Reranked, sixth block](../evidence/outage/traces/r005-fixed.json) | 9 | 0.09218 | 0.05415 | 1,234.16 |

These were additional measurements selected because jobs had stopped. The primary and reranking tables still count those failures. Their original decisions authorize no patch. The recovered scores show why conditioning only on complete cases can change the apparent policy comparison. They cannot recover the original time to target or say what the host would have done without an outage.

For a new study, `arx inspect` estimates checkpoint volume before launch and `arx status` estimates the remaining tensor payload. Both report free space at the time of the command. They cannot reserve storage or predict other users' writes. Allow additional capacity for the proposal model, datasets, logs, temporary writes, test repeats and release archives.
