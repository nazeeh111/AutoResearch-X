# Experiment protocol

The primary question is whether a search procedure produces a *better deployed recipe* at a fixed allocation. A second question asks when a change that looks good early loses its advantage.

## Registered inputs

The primary measurement implementation is [767fe60](https://github.com/nazeeh111/AutoResearch-X/commit/767fe60d1e0c8d61f4ae3dd8ea2000b0b8d1750c). Its ten measurement files have combined SHA-256 `d83ae2a55d5f2fb44f54960f3fba75977b01da8341b356ffeda0cd3ae1cf31e8`. The comparison uses the [byte plan](../examples/nanochat/plan.json), master seed 41321 and six paired blocks. All policies are assigned to every block. Their execution order is shuffled with a deterministic seed in each block. This protocol description was written while searches were running. The objective, threshold, seeds, horizon and search allocations were fixed in the initial study record before the first trial. No external preregistration is claimed.

The objective is elapsed active time to a *confirmed* mean of at most 3.5 bits per byte in each of two settings. Time includes unsuccessful jobs. Completion is observed at the terminal gate. A miss is censored at the observed campaign cost. The conditional mean time among hits is reported with its denominator. We also report deployed mean loss across settings at the common work allocation. One confirmation opportunity is available per campaign.

The [intermediate commitment](../evidence/byte-prefixes.json) records a hash for each of the 42 search prefixes, the plan, the calibration digest and the pilot head. It was published with 440 development jobs on disk, including 31 complete searches, one with six jobs and ten still empty. The final ledger must extend every committed prefix. This intermediate checkpoint neither chooses a winner nor substitutes for the later study-wide freeze. It cannot attest to activity outside the controller.

## Search and selection

A calibration bank contains 12 complete trajectories with a measurement at 32 updates and a continuation to 64. One uses the baseline and the rest use seeded marginal sweeps. The bank is created before search from development measurements alone. It is common to all blocks. Methods without recall cannot query it during search. The hyperparameter control uses it only to choose a good-set fraction and pseudocounts by leave-two-out ordering accuracy.

Each campaign starts with two independent initializations at the same seed. Their scores must agree within numerical tolerance. Then 12 slots each buy a 32-update interval, development scoring and a padded 384-token forward pass of Qwen3-0.6B Q4_K_M. The model ranks eight recipe options by next-token logits for the letters A through H. The order of options is seeded. The model can exhibit position bias. It does not write unrestricted source or claim the result. Hardware was a shared Apple silicon CPU. Each trainer uses one thread. The assistant ranker uses up to two CPU threads for a batch.

| Recorded name | Allocation | How the nomination is chosen |
| --- | --- | --- |
| `greedy` | Keep the best short parent and try a local change | Lowest short loss, ties stay with the earlier recipe |
| `tpe` | Global slates and a tuned categorical Parzen density ratio | Best short result |
| `openevolve` | Upstream ProgramDatabase with two islands, feature archive, sampling and migration | Best short result |
| `fixed` | Alternate prearranged global and local moves, without recall | Best short result |
| `memory` | Same fixed move schedule, with prior trajectories | Best estimated mature utility |
| `schedule` | Adaptive replication, pruning and extensions, without recall | Best extended result if available |
| `arx` | Same adaptive rule with recall | Best extended result if available |

For fixed allocation, every third move is global and the first proposal is global. Local moves draw from a parent and can expand when a neighborhood is exhausted. The default rank is the standardized model logit. A recall or Parzen arm adds 1.5 times its standardized predictive score. Information from the current search stays available to all methods through their own observations. The memory intervention toggles access to earlier calibration trajectories.

Recall averages the four nearest recipes with weights two to the negative Hamming distance. After a short observation it adds 0.6 times the error in predicted short utility to the mature utility estimate. These constants are fixed design choices. Adaptive methods can stop an unextended branch separated from the leader by over 1.5 empirical standard deviations. On spaced decision slots they can replicate a close contender from a new seed. The final three search slots preferentially extend different short runs using the saved optimizer, with the same absolute learning-rate schedule as a fresh run. The scheduler can override a readout on a replication or extension. Such model calls still count. The independent verifier reconstructs slates and decisions from observed logits. For OpenEvolve it conditions on archived parent and inspiration observations.

The greedy component tests the keep/discard idea on the common task. The [unchanged upstream program](https://github.com/karpathy/autoresearch/blob/228791fb499afffb54b46200aca536f79142f117/program.md) specifies a different trainer and time budget. The OpenEvolve component uses its population library with this project's actions and evaluator. These controls do not measure autonomous performance of the full upstream systems.

## Final evaluation

Every search prefix and nomination in a study is bound into one freeze record. All searches must stop before a confirmation worker is started. A new model, optimizer and data sequence are used for every final job. The seed and input order match inside each baseline/candidate pair. Roles run in alternating order. Original and shifted settings use different seeds. No test score is returned to the proposer.

| Quantity | Original | Shifted |
| --- | --- | --- |
| Training bytes in Tiny Shakespeare | [0, 600000) | [680000, 900000) |
| Test bytes | [900000, 1000000) | [1000000, 1115394) |
| Context and batch | 32 by 8 | 64 by 4 |
| Parameters | 70,656 | 70,656 |
| Updates per arm and seed | 192 | 192 |
| Seeds per recipe | 5 | 5 |

The common development range is [600000, 680000). Training windows are drawn with replacement. Every development read uses 2,048 targets. Every final job has one 2,048-target test score, sampled reproducibly from its reserved span. Logits are checked using both the trainer's reduction and a separate double-precision log-sum-exp computation. Test sets are fixed public text spans and may contain repeated phrases. The shift changes both training distribution and context. It cannot isolate either cause.

For a minimizing objective, paired gain is baseline minus candidate. A maximizing objective reverses the subtraction. All ten gains must exceed the practical margin, 0.003 bits per byte for the byte task. Otherwise the original recipe is retained. This rule makes no multiplicity-adjusted claim about a family of nominations. Time-to-target and quality use the selected recipe, including the original on rejection.

## Measurement and inference

- A short-to-long reversal is a strict sign change between the first and last development readings from the same two fresh training runs. Report ties separately. Differences between distinct nominations can also be compared within the same block, seed and setting.
- Harmful transfer requires positive mean held-out gain in the original setting and negative mean gain in the shifted setting. Use beneficial original nominations as the denominator. Report nomination-level counts because repeated recipes and paired seeds are dependent.
- Matched contrasts are ARX minus scheduler-only and memory-only minus fixed for recall, then ARX minus memory-only and scheduler-only minus fixed for allocation. These are effects of policy bundles on this panel. Block-level percentile intervals enumerate ordered resamples with replacement for up to six blocks. Larger samples use 10,000 seeded resamples. No seed or pair is counted as an independent campaign. Intervals condition on the shared corpus and prior bank.
- Each complete byte campaign allocates 4,288 model updates, 1,097,728 training tokens, 168 development or test reads of 2,048 targets and 4,608 proposal tokens, plus a share of the prior bank. At a given role and horizon all policies use the same batch shape. Arithmetic costs can still differ by activation. Actual wall times can differ substantially.
- Use the ledger to report training, evaluation, proposal inference, memory and scheduling, worker overhead and errors. Selection time includes retrieving or constructing the slate. Prior creation and tuning are charged once in the observed study total, or once per method divided across its repeats for a standalone comparison. Peak worker RSS is a process high-water mark. Static storage and model files are separate. Measured time excludes the final receipt write, study setup, reporting and offline audit. Recovered requests include unobserved intervals in their ledger charges. [Cost accounting](costs.md#a-missing-response) distinguishes this charge from the active time estimate. The primary search used one worker and one ranker. Confirmation used three disjoint block workers with individual ledgers. The first job on a worker pays initialization.
- Local external charges are zero. A quality-per-dollar ratio at zero dollars is undefined. The study compares equal work and common ceilings with measured overhead. Any fixed-price reservation analysis is a simulation. It cannot establish equality of measured elapsed times.

## Whole-block sensitivity

The [follow-up plan](followup.md) keeps the primary study intact and also reports the blocks with all seven outcomes. For the latter subset, let J, S, R and F be the retained gains for Joint, Schedule, Recall and Fixed in one block. The retrieval main effect is ((J − S) + (R − F))/2. The scheduling main effect is ((J − R) + (S − F))/2. The interaction is (J − S) − (R − F). The same arithmetic is applied to raw gains and to retained gain per measured hour. Contrasts are computed inside each block before taking an interval. They describe these workloads and do not establish a rule for new domains. The separately seeded block never fills the missing value.

## Sensitivity to missing outcomes

We added two calculations after seeing the primary failures. First, estimate the same three contrasts in every block with all four relevant variants, even if a separate comparator failed. Second, keep all six blocks and compare outcomes available at the 3,600-second deadline. An absent or late decision earns no gain or target hit and incurs the full wait. Raw gains remain undefined for missing jobs. This preserves failures in the delivery comparison without assigning an unseen loss to an edit. The [within-block effects](../evidence/analysis/complete-blocks.json) and [intervals](../evidence/results.md) show all three samples separately. All sensitivity analyses leave the original choices and patch eligibility unchanged.
