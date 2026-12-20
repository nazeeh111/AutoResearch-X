# Secondary comparison of stopping decisions

This test was specified after the [primary study](protocol.md) started, before opening final scores. It leaves the primary algorithms, exposure records, nominees, estimator and comparison family unchanged. The extra policies cannot propose, reorder, test a new recipe or see a future measurement. Their only choice is when to freeze. Every possible final slate must match a funded control, including all paid prefix lengths, or the run fails.

## A counterexample

Take six candidates and four possible fresh tests. Each fresh test costs six training units. The initial observations through unit two cost 12. Each of the next two investigations costs six more to obtain another observation on every candidate. Every strategy costs 36 units.

With equal probability the first three are hits, or two of the six are hits uniformly without replacement. Current information gives no clue about the regime. The next observation distinguishes the two regimes. A subsequent signal perfectly ranks the hits. The final test itself stays closed.

| Action | First three are hits | Two random hits | Expected hits |
| --- | ---: | ---: | ---: |
| Confirm four immediately | 3 | 4/3 | 13/6 |
| Always investigate once | 3 | 1 | 2 |
| Always investigate twice | 2 | 2 | 2 |
| Investigate once, decide again | 3 | 2 | 5/2 |

Even exact comparisons of the fixed depths recommend stopping immediately. After the first investigation, confirm three in the first regime and investigate again in the second. This earns one third of a hit more in expectation. The [exact enumeration](witness.py) checks all 15 pairs and exercises the same gain calculation used in the study. It illustrates a limitation. It is separate from the benchmark data.

## Prespecified correction

Work backward from the protected reserve. Using the same separate historical audit bank, replace membership in a fixed future shortlist with membership in the actual shortlist chosen by the already fitted downstream rule. Estimate the two turnover strata with the same smoothing, conditional on being a historical hit. At each stage compare only two alternatives. Stop now, or buy the next measurements and hand the subsequent decision to that downstream rule. Break ties toward stopping. Carry the resulting realized membership back one step. The [implementation](../arx/stopping.py) fits one table per decision. Histories are reused across backward steps, so fitting-bank performance cannot establish generalization.

Hold the calibrated ranker, resource schedule and work constant. Compare the backward rule to three policies.

* **Fixed horizons** uses the primary exchange policy. It compares all later fixed depths, buys one stage and replans.
* **One step** uses the same retention estimate but compares only to freezing at the next depth.
* **Least squares** uses a direct estimate of future hit count minus current hit count. Fit backward on the same history, regressing on an intercept, turnover, probabilities in rank order and their interactions with turnover. The ridge penalty is one except on the intercept. This is a continuation regression control inspired by [Longstaff and Schwartz](https://doi.org/10.1093/rfs/14.1.113).

Commit the three additional decision paths and fitted policies before any assessment. For each primary suite, use a paired bootstrap of whole-task mean hit counts for these three differences. Use 20,000 draws and the same simultaneous max-deviation construction as in the primary test, with seeds 77701 on LCBench and 77702 on fresh tasks. Use 77703 for the descriptive architecture archive. Require a positive lower simultaneous bound to report a gain against a named alternative. Show all three contrasts even if they disagree. Treat the comparison as a separate secondary analysis. It does not replace a failed primary comparison.

The extra CPU and memory for policy fitting and decisions are recorded separately. Using an existing trajectory debits the same original work, including its reserved evaluations, even on a cache hit. Model fitting and retrospective validation in this test use the same bank as in the primary study. No extra final labels are bought.
