# Results by workload

231 of 235 scheduled campaigns completed. Across these panels, active job time plus one copy of each calibration bank totaled 26.756 hours. This is a sum over jobs on a shared CPU host. Jobs can overlap. External charges were $0, so measured gain per dollar is undefined.

[Method costs](costs.csv) · [One-time charges](accounting.csv) · [Campaign files](README.md) · [Study design](../docs/protocol.md) · [Cost assumptions](../docs/costs.md)

Each block evaluates all policies selected for the panel. Joint uses both retrieval and adaptive scheduling. Recall uses retrieval on a fixed schedule. Schedule allocates trials without earlier pilot trajectories. Archive uses the OpenEvolve population library. Greedy applies keep-or-discard behavior to the same task. The [unchanged upstream baseline](karpathy.json) was ineligible and contributes no score.

| Panel | Scheduled | Promoted | Target hits | Failed | Harmful / source positive | Active seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Byte decoder](analysis/bytes.csv) | 42 | 30 | 27 | 4 | 1 / 36 | 81300.82 |
| [Generated trace to RTL](analysis/rtl.csv) | 8 | 0 | 4 | 0 | 2 / 2 | 13849.65 |
| [Online packing](analysis/packing.csv) | 42 | 1 | 0 | 0 | 0 / 12 | 129.28 |
| [Shop dispatch](analysis/dispatch.csv) | 3 | 3 | 0 | 0 | 0 / 3 | 10.51 |
| [Departure lookup](analysis/repair.csv) | 14 | 14 | 2 | 0 | 0 / 14 | 41.67 |
| [Courier routes](analysis/routing.csv) | 21 | 21 | 21 | 0 | 0 / 21 | 297.27 |
| [Text compression](analysis/compression.csv) | 21 | 19 | 0 | 0 | 0 / 21 | 254.11 |
| [Crossing curves, simulation](analysis/simulator.csv) | 84 | 4 | 1 | 0 | 0 / 4 | 438.91 |

The totals cover the scheduled panels only. Active time omits recovered job overhead because it includes an unobserved interval. [The recovery note](../docs/followup.md) explains the separate charge retained in the CSV. Separate audits include the [single-decision simulation](interventions/runtime.json), [fresh-search repeatability check](reproduction/comparison.json), cross-corpus study and independent rechecks. A harmful transfer improves the original mean and worsens the shifted mean before the gate.

## Reading the estimates

- Quality averages the selected score over both settings. A rejection selects the baseline. Gains are signed so positive values favor an edit. Raw gain describes the attempted edit. Retained gain is zero after rejection.
- Hit counts use every scheduled campaign as the denominator. Time to target includes only hits at the terminal decision. Non-hits are censored. Missing quality and time are marked with a dash.
- Brackets give 95% percentile intervals resampling campaign blocks. An interval with very few observations has little precision. The contrast tables subtract the second policy from the first within block.
- Each standalone method bears its amortized pilot cost. The joint totals above count each bank only once. The cost table gives per-campaign means of time components, tokens and process high-water measurements. A zero in a memory column can mean no reading was available. Documented training tokens include additional progress established by [unfinished checkpoints](partial-work/). No timing is added twice. Token counts omit any unobserved work.

### Cost of all timed work

The [cost inventory](accounting.csv) includes the scheduled studies above, extra training, the separate sensitivity block, recorded cold checks, failures, repeatability experiments and timed audits. These receipts total 53.976 ledger hours. Removing 12.885 hours of overhead on recovered jobs leaves an estimated 41.091 hours of activity. This is summed job time on a shared CPU. [Scope and exclusions](../docs/costs.md#which-timers-enter-the-total) · [Totals](analysis/accounting.json)

## Byte decoder

[Raw trials](bytes/traces/) · [Decisions](bytes/decisions.json) · [Estimates](analysis/bytes.json)

Metric in bits per byte, lower is better. The target is 3.5 in each setting and the strict gain margin is 0.003. A short trial uses 32 units. Each confirmation job uses 192, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 3.4596 [3.4291, 3.4891] | 0.0815 [0.0628, 0.1037] | 0.0815 [0.0628, 0.1037] | 6/6 | 5/6 | 2187.7 [1625.2, 2756.0] |
| Parzen | 3.4887 [3.4423, 3.5643] | 0.0799 [0.0334, 0.1139] | 0.0688 [0.0000, 0.1139] | 2/6 | 2/6 | 1687.2 [1658.4, 1716.0] |
| Archive | 3.5176 [3.4880, 3.5469] | 0.0154 [-0.0193, 0.0515] | 0.0235 [0.0000, 0.0520] | 2/6 | 2/6 | 1979.0 [1111.3, 2846.7] |
| Fixed | 3.4690 [3.4237, 3.5148] | 0.0822 [0.0483, 0.1160] | 0.0721 [0.0280, 0.1151] | 4/6 | 4/6 | 1863.6 [1366.7, 2382.7] |
| Recall | 3.4262 [3.4061, 3.4444] | 0.1149 [0.0974, 0.1299] | 0.1149 [0.0974, 0.1299] | 6/6 | 6/6 | 2150.5 [1966.6, 2386.9] |
| Schedule | 3.4873 [3.4547, 3.5174] | 0.0595 [0.0397, 0.0813] | 0.0538 [0.0269, 0.0804] | 5/6 | 3/6 | 2163.9 [1685.8, 2508.8] |
| Joint | 3.4230 [3.3965, 3.4560] | 0.1136 [0.0901, 0.1317] | 0.1136 [0.0901, 0.1317] | 5/6 | 5/6 | 2312.7 [1875.9, 2658.9] |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 5 | 0.0561 [0.0089, 0.0997] | 4 | 1 | 5 |
| Recall minus Fixed | 6 | 0.0428 [0.0107, 0.0812] | 5 | 1 | 6 |
| Joint minus Recall | 5 | 0.0032 [-0.0268, 0.0305] | 2 | 2 | 4 |
| Schedule minus Fixed | 6 | -0.0183 [-0.0609, 0.0341] | 1 | 4 | 6 |
| Joint minus Greedy | 5 | 0.0298 [-0.0011, 0.0606] | 3 | 2 | 5 |
| Joint minus Parzen | 2 | -0.0007 [-0.0240, 0.0226] | 1 | 1 | 2 |
| Joint minus Archive | 5 | 0.0853 [0.0295, 0.1304] | 4 | 1 | 5 |

Failure in [r000-tpe](bytes/traces/r000-tpe.json) with TimeoutError. The baseline remains selected.

Failure in [r001-arx](bytes/traces/r001-arx.json) with TimeoutError. The baseline remains selected.

Failure in [r002-tpe](bytes/traces/r002-tpe.json) with TimeoutError. The baseline remains selected.

Failure in [r005-tpe](bytes/traces/r005-tpe.json) with TimeoutError. The baseline remains selected.

The order reversed in 21 of 380 non-tied comparisons against the baseline and 289 of 1010 comparisons between distinct nominations. There were 0 tied nomination comparisons. Endpoints use the first and last development readings of fresh runs.

## Generated trace to RTL

[Raw trials](rtl/traces/) · [Decisions](rtl/decisions.json) · [Estimates](analysis/rtl.json)

Metric in bits per output bit, lower is better. The target is 0.05 in each setting and the strict gain margin is 0.0001. A short trial uses 24 units. Each confirmation job uses 144, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 0.0404 [0.0234, 0.0574] | -0.0380 [-0.0479, -0.0281] | 0.0000 [0.0000, 0.0000] | 0/2 | 1/2 | 1270.1 |
| Parzen | 0.0404 [0.0234, 0.0574] | -0.0511 [-0.0969, -0.0053] | 0.0000 [0.0000, 0.0000] | 0/2 | 1/2 | 2418.0 |
| Archive | 0.0404 [0.0234, 0.0574] | -0.0631 [-0.1051, -0.0210] | 0.0000 [0.0000, 0.0000] | 0/2 | 1/2 | 1857.3 |
| Joint | 0.0404 [0.0234, 0.0574] | -0.0127 [-0.0274, 0.0020] | 0.0000 [0.0000, 0.0000] | 0/2 | 1/2 | 1826.5 |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Greedy | 2 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 2 |
| Joint minus Parzen | 2 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 2 |
| Joint minus Archive | 2 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 2 |

The order reversed in 55 of 80 non-tied comparisons against the baseline and 50 of 120 comparisons between distinct nominations. There were 0 tied nomination comparisons. Endpoints use the first and last development readings of fresh runs.

## Online packing

[Raw trials](packing/traces/) · [Decisions](packing/decisions.json) · [Estimates](analysis/packing.json)

Metric in excess bins, lower is better. The target is 1.1 in each setting and the strict gain margin is 0.01. A short trial uses 5 units. Each confirmation job uses 30, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 1.1944 [1.1628, 1.2211] | 0.0167 [0.0000, 0.0500] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |
| Parzen | 1.1944 [1.1628, 1.2211] | 0.0267 [0.0056, 0.0561] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |
| Archive | 1.1944 [1.1628, 1.2211] | 0.0194 [0.0000, 0.0528] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |
| Fixed | 1.1944 [1.1628, 1.2211] | 0.0167 [0.0000, 0.0500] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |
| Recall | 1.1944 [1.1628, 1.2211] | 0.0167 [0.0000, 0.0500] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |
| Schedule | 1.1806 [1.1211, 1.2211] | 0.0122 [-0.0411, 0.0639] | 0.0139 [0.0000, 0.0417] | 1/6 | 0/6 | — |
| Joint | 1.1944 [1.1628, 1.2211] | 0.0189 [0.0000, 0.0522] | 0.0000 [0.0000, 0.0000] | 0/6 | 0/6 | — |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 6 | -0.0139 [-0.0417, 0.0000] | 0 | 1 | 2 |
| Recall minus Fixed | 6 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 0 |
| Joint minus Recall | 6 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 1 |
| Schedule minus Fixed | 6 | 0.0139 [0.0000, 0.0417] | 1 | 0 | 2 |
| Joint minus Greedy | 6 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 1 |
| Joint minus Parzen | 6 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 3 |
| Joint minus Archive | 6 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 1 |

## Shop dispatch

[Raw trials](dispatch/traces/) · [Decisions](dispatch/decisions.json) · [Estimates](analysis/dispatch.json)

Metric in weighted minutes late, lower is better. The target is 20 in each setting and the strict gain margin is 0.01. A short trial uses 4 units. Each confirmation job uses 24, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Joint | 19.2923 [18.1061, 20.5152] | 36.7065 [35.1164, 38.4292] | 36.7065 [35.1164, 38.4292] | 3/3 | 0/3 | — |

## Departure lookup

[Raw trials](repair/traces/) · [Decisions](repair/decisions.json) · [Estimates](analysis/repair.json)

Metric in answer accuracy, higher is better. The target is 0.9 in each setting and the strict gain margin is 0.05. A short trial uses 12 units. Each confirmation job uses 72, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 0.6653 [0.3306, 1.0000] | 0.5840 [0.2528, 0.9153] | 0.5840 [0.2528, 0.9153] | 2/2 | 1/2 | 4.1 |
| Parzen | 0.8840 [0.7681, 1.0000] | 0.8028 [0.6833, 0.9222] | 0.8028 [0.6833, 0.9222] | 2/2 | 1/2 | 4.1 |
| Archive | 0.3403 [0.3236, 0.3569] | 0.2590 [0.2389, 0.2792] | 0.2590 [0.2389, 0.2792] | 2/2 | 0/2 | — |
| Fixed | 0.7694 [0.7681, 0.7708] | 0.6882 [0.6833, 0.6931] | 0.6882 [0.6833, 0.6931] | 2/2 | 0/2 | — |
| Recall | 0.7694 [0.7681, 0.7708] | 0.6882 [0.6833, 0.6931] | 0.6882 [0.6833, 0.6931] | 2/2 | 0/2 | — |
| Schedule | 0.7694 [0.7681, 0.7708] | 0.6882 [0.6833, 0.6931] | 0.6882 [0.6833, 0.6931] | 2/2 | 0/2 | — |
| Joint | 0.4729 [0.3069, 0.6389] | 0.3917 [0.2292, 0.5542] | 0.3917 [0.2292, 0.5542] | 2/2 | 0/2 | — |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 2 | -0.2965 [-0.4639, -0.1292] | 0 | 2 | 2 |
| Recall minus Fixed | 2 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 2 |
| Joint minus Recall | 2 | -0.2965 [-0.4639, -0.1292] | 0 | 2 | 2 |
| Schedule minus Fixed | 2 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 0 |
| Joint minus Greedy | 2 | -0.1924 [-0.3611, -0.0236] | 0 | 2 | 2 |
| Joint minus Parzen | 2 | -0.4111 [-0.6931, -0.1292] | 0 | 2 | 2 |
| Joint minus Archive | 2 | 0.1326 [-0.0500, 0.3153] | 1 | 1 | 2 |

## Courier routes

[Raw trials](routing/traces/) · [Decisions](routing/decisions.json) · [Estimates](analysis/routing.json)

Metric in normalized length, lower is better. The target is 1 in each setting and the strict gain margin is 0.002. A short trial uses 4 units. Each confirmation job uses 20, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 0.8767 [0.8609, 0.8888] | 0.1134 [0.0990, 0.1335] | 0.1134 [0.0990, 0.1335] | 3/3 | 3/3 | 13.5 [11.5, 15.9] |
| Parzen | 0.8672 [0.8546, 0.8782] | 0.1229 [0.1096, 0.1336] | 0.1229 [0.1096, 0.1336] | 3/3 | 3/3 | 14.3 [13.1, 16.4] |
| Archive | 0.8901 [0.8591, 0.9366] | 0.1000 [0.0578, 0.1290] | 0.1000 [0.0578, 0.1290] | 3/3 | 3/3 | 14.1 [12.4, 15.3] |
| Fixed | 0.8590 [0.8535, 0.8688] | 0.1311 [0.1255, 0.1343] | 0.1311 [0.1255, 0.1343] | 3/3 | 3/3 | 15.0 [13.2, 17.7] |
| Recall | 0.8545 [0.8545, 0.8546] | 0.1356 [0.1333, 0.1399] | 0.1356 [0.1333, 0.1399] | 3/3 | 3/3 | 14.3 [11.5, 16.9] |
| Schedule | 0.8561 [0.8544, 0.8592] | 0.1341 [0.1335, 0.1351] | 0.1341 [0.1335, 0.1351] | 3/3 | 3/3 | 16.9 [13.5, 20.6] |
| Joint | 0.8553 [0.8545, 0.8568] | 0.1348 [0.1333, 0.1376] | 0.1348 [0.1333, 0.1376] | 3/3 | 3/3 | 15.3 [14.0, 16.2] |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 3 | 0.0008 [-0.0002, 0.0025] | 1 | 1 | 2 |
| Recall minus Fixed | 3 | 0.0045 [-0.0010, 0.0144] | 1 | 1 | 2 |
| Joint minus Recall | 3 | -0.0008 [-0.0023, 0.0000] | 0 | 1 | 1 |
| Schedule minus Fixed | 3 | 0.0029 [-0.0008, 0.0096] | 1 | 1 | 2 |
| Joint minus Greedy | 3 | 0.0214 [0.0041, 0.0343] | 3 | 0 | 3 |
| Joint minus Parzen | 3 | 0.0119 [0.0000, 0.0237] | 2 | 0 | 2 |
| Joint minus Archive | 3 | 0.0348 [0.0045, 0.0798] | 3 | 0 | 3 |

## Text compression

[Raw trials](compression/traces/) · [Decisions](compression/decisions.json) · [Estimates](analysis/compression.json)

Metric in compressed fraction, lower is better. The target is 0.55 in each setting and the strict gain margin is 1e-05. A short trial uses 16 units. Each confirmation job uses 96, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 0.5623 [0.5617, 0.5628] | 0.0140 [0.0139, 0.0141] | 0.0140 [0.0139, 0.0141] | 3/3 | 0/3 | — |
| Parzen | 0.5623 [0.5617, 0.5627] | 0.0140 [0.0139, 0.0141] | 0.0140 [0.0139, 0.0141] | 3/3 | 0/3 | — |
| Archive | 0.5653 [0.5617, 0.5716] | 0.0110 [0.0050, 0.0141] | 0.0110 [0.0050, 0.0141] | 3/3 | 0/3 | — |
| Fixed | 0.5670 [0.5617, 0.5767] | 0.0094 [0.0002, 0.0141] | 0.0093 [0.0000, 0.0141] | 2/3 | 0/3 | — |
| Recall | 0.5623 [0.5617, 0.5628] | 0.0140 [0.0139, 0.0141] | 0.0140 [0.0139, 0.0141] | 3/3 | 0/3 | — |
| Schedule | 0.5699 [0.5626, 0.5767] | 0.0064 [0.0002, 0.0140] | 0.0064 [0.0000, 0.0140] | 2/3 | 0/3 | — |
| Joint | 0.5623 [0.5617, 0.5627] | 0.0140 [0.0139, 0.0141] | 0.0140 [0.0139, 0.0141] | 3/3 | 0/3 | — |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 3 | 0.0076 [0.0000, 0.0139] | 3 | 0 | 3 |
| Recall minus Fixed | 3 | 0.0046 [0.0000, 0.0139] | 2 | 0 | 3 |
| Joint minus Recall | 3 | 0.0000 [0.0000, 0.0000] | 2 | 0 | 2 |
| Schedule minus Fixed | 3 | -0.0030 [-0.0089, 0.0000] | 0 | 1 | 2 |
| Joint minus Greedy | 3 | 0.0000 [0.0000, 0.0000] | 3 | 0 | 3 |
| Joint minus Parzen | 3 | 0.0000 [0.0000, 0.0000] | 2 | 0 | 2 |
| Joint minus Archive | 3 | 0.0030 [0.0000, 0.0089] | 3 | 0 | 3 |

## Crossing curves, simulation

[Raw trials](simulator/traces/) · [Decisions](simulator/decisions.json) · [Estimates](analysis/simulator.json)

Metric in synthetic loss, lower is better. The target is 1.8 in each setting and the strict gain margin is 0.005. A short trial uses 10 units. Each confirmation job uses 80, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 1.7498 [1.7430, 1.7570] | -0.4670 [-0.5849, -0.3508] | 0.0000 [0.0000, 0.0000] | 0/12 | 0/12 | — |
| Parzen | 1.7498 [1.7430, 1.7570] | -0.4350 [-0.4859, -0.3683] | 0.0000 [0.0000, 0.0000] | 0/12 | 0/12 | — |
| Archive | 1.7473 [1.7377, 1.7563] | -0.3344 [-0.4707, -0.2088] | 0.0025 [0.0000, 0.0075] | 1/12 | 0/12 | — |
| Fixed | 1.7498 [1.7430, 1.7570] | -0.4194 [-0.5862, -0.2710] | 0.0000 [0.0000, 0.0000] | 0/12 | 0/12 | — |
| Recall | 1.7498 [1.7430, 1.7570] | -0.2264 [-0.3045, -0.1498] | 0.0000 [0.0000, 0.0000] | 0/12 | 0/12 | — |
| Schedule | 1.7423 [1.7302, 1.7539] | -0.1830 [-0.3235, -0.0801] | 0.0075 [0.0000, 0.0150] | 3/12 | 1/12 | 5.7 |
| Joint | 1.7498 [1.7430, 1.7570] | -0.2063 [-0.2915, -0.1485] | 0.0000 [0.0000, 0.0000] | 0/12 | 0/12 | — |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 12 | -0.0075 [-0.0150, 0.0000] | 0 | 3 | 11 |
| Recall minus Fixed | 12 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 10 |
| Joint minus Recall | 12 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 7 |
| Schedule minus Fixed | 12 | 0.0075 [0.0000, 0.0150] | 3 | 0 | 10 |
| Joint minus Greedy | 12 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 11 |
| Joint minus Parzen | 12 | 0.0000 [0.0000, 0.0000] | 0 | 0 | 11 |
| Joint minus Archive | 12 | -0.0025 [-0.0075, 0.0000] | 0 | 1 | 12 |

## What was available by the deadline?

All six primary blocks enter each estimate. A missed target, failure or late result consumes the full simulated 3,600 s slot. For a hit, capped wait uses measured completion time. The reserved price is hypothetical at $1 per hour with no fee per proposal. It charges idle time. The disposition of a job and the time recorded in its trace stay unchanged.

| Policy | Deliveries | Hits | Mean capped wait (s) | Gain per simulated reserved dollar |
| --- | ---: | ---: | ---: | ---: |
| Greedy | 6/6 | 5/6 | 2423.1 [1785.9, 3046.7] | 0.0815 [0.0628, 0.1037] |
| Parzen | 3/6 | 2/6 | 2962.4 [2315.2, 3600.0] | 0.0344 [0.0000, 0.0724] |
| Archive | 6/6 | 2/6 | 3059.7 [2230.1, 3600.0] | 0.0235 [0.0000, 0.0520] |
| Fixed | 6/6 | 4/6 | 2442.4 [1698.0, 3186.9] | 0.0721 [0.0280, 0.1151] |
| Recall | 6/6 | 6/6 | 2150.5 [1966.6, 2386.9] | 0.1149 [0.0974, 0.1299] |
| Schedule | 6/6 | 3/6 | 2881.9 [2243.9, 3418.1] | 0.0538 [0.0269, 0.0804] |
| Joint | 5/6 | 5/6 | 2527.3 [2017.1, 3028.3] | 0.0946 [0.0527, 0.1276] |

[Paired estimates at four equal deadlines](analysis/reservations.json) include changes in gain, capped wait and hit rate. All intervals condition on the same pilot bank. The six-block estimates measure delivery in the observed environment. The next table restricts the analysis to blocks with no missing outcome.

### Policy changes at shorter deadlines

The gain differences below use all six scheduled blocks. Each policy keeps its actual timing. This retrospective calculation varies only the point at which an unfinished decision is counted as zero improvement. Retrieval changes both proposal selection and potentially nomination. The estimates cannot isolate an individual step.

| Seconds | Retrieval | Scheduling | Interaction |
| ---: | ---: | ---: | ---: |
| 900 | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000] |
| 1,800 | -0.0162 [-0.0332, -0.0002] | 0.0008 [-0.0226, 0.0253] | 0.0430 [-0.0359, 0.1480] |
| 2,700 | 0.0305 [-0.0115, 0.0662] | -0.0136 [-0.0373, 0.0092] | -0.0045 [-0.0954, 0.0840] |
| 3,600 | 0.0418 [0.0149, 0.0690] | -0.0193 [-0.0603, 0.0115] | -0.0020 [-0.0709, 0.0534] |

## Primary byte study on fully observed blocks

All seven methods finished in blocks 4, 5 (numbered from 1). This sensitivity analysis removes a whole block if any of its seven campaigns is missing. The scheduled analysis above retains every block. The calibration charge per campaign is unchanged. [Numerical results](analysis/complete-blocks.json)

| Policy | Quality | Retained gain | Promoted | Hits | Mean seconds if hit | Mean capped wait |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 3.4886 [3.4811, 3.4961] | 0.0654 [0.0601, 0.0708] | 2/2 | 1/2 | 1997.4 | 2798.7 [1997.4, 3600.0] |
| Parzen | 3.4509 [3.4423, 3.4595] | 0.1031 [0.0924, 0.1139] | 2/2 | 2/2 | 1687.2 [1658.4, 1716.0] | 1687.2 [1658.4, 1716.0] |
| Archive | 3.5113 [3.4664, 3.5562] | 0.0427 [0.0000, 0.0855] | 1/2 | 1/2 | 1111.3 | 2355.6 [1111.3, 3600.0] |
| Fixed | 3.5088 [3.4657, 3.5519] | 0.0453 [0.0000, 0.0905] | 1/2 | 1/2 | 1347.8 | 2473.9 [1347.8, 3600.0] |
| Recall | 3.4397 [3.4287, 3.4507] | 0.1144 [0.1055, 0.1232] | 2/2 | 2/2 | 1985.1 [1905.5, 2064.7] | 1985.1 [1905.5, 2064.7] |
| Schedule | 3.4835 [3.4500, 3.5170] | 0.0705 [0.0392, 0.1019] | 2/2 | 1/2 | 1685.8 | 2642.9 [1685.8, 3600.0] |
| Joint | 3.4516 [3.4197, 3.4835] | 0.1024 [0.0684, 0.1365] | 2/2 | 2/2 | 2323.3 [2088.9, 2557.8] | 2323.3 [2088.9, 2557.8] |

A miss contributes the full 3,600 s reservation to capped wait. The two main effects average over the other factor. The interaction subtracts the recall effect at fixed scheduling from its effect under adaptive scheduling. These are paired descriptive estimates on the same complete blocks.

| Contrast | Retained gain | Raw gain | Retained gain per active hour |
| --- | ---: | ---: | ---: |
| Retrieval | 0.0505 [0.0449, 0.0561] | 0.0448 [0.0335, 0.0561] | 0.0523 [0.0381, 0.0665] |
| Scheduling | 0.0067 [-0.0102, 0.0235] | 0.0010 [-0.0102, 0.0121] | -0.0182 [-0.0878, 0.0513] |
| Interaction | -0.0372 [-0.1567, 0.0824] | -0.0258 [-0.1339, 0.0824] | -0.0703 [-0.3326, 0.1919] |
| Joint minus Schedule | 0.0319 [-0.0335, 0.0973] | 0.0319 [-0.0335, 0.0973] | 0.0172 [-0.0997, 0.1341] |
| Recall minus Fixed | 0.0691 [0.0150, 0.1232] | 0.0577 [0.0150, 0.1004] | 0.0875 [-0.0579, 0.2328] |
| Joint minus Recall | -0.0119 [-0.0548, 0.0310] | -0.0119 [-0.0548, 0.0310] | -0.0534 [-0.1150, 0.0082] |
| Schedule minus Fixed | 0.0253 [-0.0514, 0.1019] | 0.0139 [-0.0514, 0.0791] | 0.0169 [-0.1838, 0.2176] |
| Joint minus Greedy | 0.0370 [-0.0024, 0.0764] | 0.0370 [-0.0024, 0.0764] | 0.0426 [-0.0097, 0.0949] |
| Joint minus Parzen | -0.0007 [-0.0240, 0.0226] | -0.0007 [-0.0240, 0.0226] | -0.0655 [-0.0759, -0.0552] |
| Joint minus Archive | 0.0597 [-0.0171, 0.1365] | 0.0705 [-0.0171, 0.1580] | 0.0165 [-0.1590, 0.1921] |

## How missing campaigns affect the two factors

This additional sensitivity check was specified after seeing the outcomes. It compares Fixed, Recall, Schedule and Joint. The four-policy rows omit a block only if a required policy is missing. The scheduled rows charge a full reservation per policy. A decision unavailable by the deadline earns zero gain and no hit. Every miss incurs the entire wait. Gain is in bits per byte. Positive differences favor the change for gain and hit rate, negative differences favor it for waiting time.

| Sample | Blocks | Change | Retained gain | Hit rate difference | Capped wait difference (s) |
| --- | ---: | --- | ---: | ---: | ---: |
| Four policies complete | 5 | Retrieval | 0.0528 [0.0341, 0.0764] | 0.400 [0.100, 0.700] | -457.6 [-850.4, -158.1] |
| Four policies complete | 5 | Scheduling | 0.0000 [-0.0159, 0.0161] | 0.000 [-0.300, 0.300] | 240.6 [-418.5, 903.7] |
| Four policies complete | 5 | Interaction | 0.0065 [-0.0778, 0.0623] | 0.000 [-0.600, 0.600] | 63.9 [-1279.2, 1407.1] |
| All scheduled | 6 | Retrieval | 0.0418 [0.0149, 0.0690] | 0.333 [0.083, 0.667] | -323.3 [-735.1, 14.9] |
| All scheduled | 6 | Scheduling | -0.0193 [-0.0603, 0.0115] | -0.167 [-0.583, 0.167] | 408.1 [-158.3, 974.0] |
| All scheduled | 6 | Interaction | -0.0020 [-0.0709, 0.0534] | 0.000 [-0.500, 0.500] | -62.8 [-1182.1, 1066.2] |

The [within-block differences](analysis/complete-blocks.json) preserve the pairing. The proposal model, evaluation settings and pilot bank are shared. Excluding otherwise usable blocks because a comparator was missing changes the sample. None of these calculations fills in an unobserved score.

## Using retrieval only to choose the finalist

The [one-step diagnostic](../docs/readout.md) kept all six fixed searches exactly as run. Retrieval changed 4 finalists. Each alternative was allocated 20 additional jobs. This diagnostic adds an estimated 11014.67 seconds of confirmation and selection plus 226.88 seconds of offline analysis. Its ledger also includes 2140.17 seconds of overhead during an outage. Both are outside the principal study costs.

| Control | Original | With prior | Selected quality before | After | Change in raw gain | Change in retained gain |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| [r000-fixed](readout/traces/r000-fixed.json) | s010 | s011 | 3.5321 | 3.4731 | +0.0210 | +0.0590 |
| [r001-fixed](readout/traces/r001-fixed.json) | s013 | s013 | 3.4354 | 3.4354 | +0.0000 | +0.0000 |
| [r002-fixed](readout/traces/r002-fixed.json) | s013 | s012 | 3.4485 | 3.5259 | -0.0463 | -0.0774 |
| [r003-fixed](readout/traces/r003-fixed.json) | s011 | s012 | 3.4657 | 3.4661 | -0.0005 | -0.0005 |
| [r004-fixed](readout/traces/r004-fixed.json) | s013 | s013 | 3.5519 | 3.5519 | +0.0000 | +0.0000 |
| [r005-fixed](readout/traces/r005-fixed.json) | s012 | s007 | — | — | — | — |

Across 5 pairs of completed campaigns, the change in raw gain was -0.0051 [-0.0278, 0.0125]. For retained gain the change was -0.0038 [-0.0464, 0.0353]. Exact repetition held for 70 of 70 common role scores. [Full diagnostic](analysis/readout.json)

## After the storage outage

One [separate diagnostic](../docs/storage.md) repeated the four interrupted paired tests from step zero. It took 5165.87 additional seconds. Of 44 jobs observed twice, 44 had exactly equal scores. These checks do not replace the original failures.

| Original campaign | Experiment | Independent result | Weakest gain |
| --- | --- | --- | ---: |
| [r000-tpe](outage/traces/r000-tpe.json) | Primary | Clears margin | +0.05702 |
| [r001-arx](outage/traces/r001-arx.json) | Primary | Clears margin | +0.09697 |
| [r002-tpe](outage/traces/r002-tpe.json) | Primary | Clears margin | +0.06733 |
| [r005-fixed](outage/traces/r005-fixed.json) | Selection only | Clears margin | +0.05415 |

## Separate seven-policy byte study

The [additional block](../docs/followup.md) used a different seed, a new development bank and the version 3 population adapter. It ran for 14767.28 active seconds with 5 failures. Each policy bears the full calibration cost when considered on its own. This block is excluded from the totals above. One observation gives no between-block uncertainty estimate.

[Raw trials](followup/traces/) · [Decisions](followup/decisions.json) · [Estimates](analysis/followup.json)

Metric in bits per byte, lower is better. The target is 3.5 in each setting and the strict gain margin is 0.003. A short trial uses 32 units. Each confirmation job uses 192, with 5 pairs per setting.

| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Greedy | 3.4268 | 0.1117 | 0.1117 | 1/1 | 1/1 | 2250.3 |
| Parzen | — | — | — | 0/1 | 0/1 | — |
| Archive | — | — | — | 0/1 | 0/1 | — |
| Fixed | — | — | — | 0/1 | 0/1 | — |
| Recall | 3.4333 | 0.1053 | 0.1053 | 1/1 | 1/1 | 2606.6 |
| Schedule | — | — | — | 0/1 | 0/1 | — |
| Joint | — | — | — | 0/1 | 0/1 | — |

| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |
| --- | ---: | ---: | ---: | ---: | ---: |
| Joint minus Schedule | 0 | — | 0 | 0 | 0 |
| Recall minus Fixed | 0 | — | 0 | 0 | 0 |
| Joint minus Recall | 0 | — | 0 | 0 | 0 |
| Schedule minus Fixed | 0 | — | 0 | 0 | 0 |
| Joint minus Greedy | 0 | — | 0 | 0 | 0 |
| Joint minus Parzen | 0 | — | 0 | 0 | 0 |
| Joint minus Archive | 0 | — | 0 | 0 | 0 |

Failure in [r000-openevolve](followup/traces/r000-openevolve.json) with TimeoutError. The baseline remains selected.

Failure in [r000-arx](followup/traces/r000-arx.json) with TimeoutError. The baseline remains selected.

Failure in [r000-tpe](followup/traces/r000-tpe.json) with TimeoutError. The baseline remains selected.

Failure in [r000-schedule](followup/traces/r000-schedule.json) with TimeoutError. The baseline remains selected.

Failure in [r000-fixed](followup/traces/r000-fixed.json) with TimeoutError. The baseline remains selected.

The order reversed in 0 of 20 non-tied comparisons against the baseline and 6 of 10 comparisons between distinct nominations. There were 0 tied nomination comparisons. Endpoints use the first and last development readings of fresh runs.
