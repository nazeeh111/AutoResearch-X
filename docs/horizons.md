# Continue or repeat a short training run?

This diagnostic was specified during the fourth search block, before byte confirmation. It compares information at the same number of optimizer updates, conditional on the recipes nominated by the seven methods and the unchanged recipe. It cannot nominate, revise or promote a recipe. Favorable results would apply to this pool, with selection bias from the earlier search.

## Inputs and predictions

Use complete paired jobs from the byte panel. Within each block deduplicate identical recipes, including baseline nominations. Require identical curves and scores for duplicate recipe, setting and seed combinations. Report incomplete arms and blocks without a pair. The calibration bank and observations used to predict an ordering are restricted to development measurements.

For each ordered pair of distinct original-setting seed indices among five, call them A and B. Form six predictors of relative performance from the same frozen portfolio.

| Name | Information used for each recipe | Updates per recipe |
| --- | --- | ---: |
| Prior | Four-neighbor calibration forecast alone | 0 new |
| Short | Loss at 32 on A | 32 |
| Corrected | Prior plus 0.6 of the short residual on A | 32 |
| Replicate | Average loss at 32 on A and B | 64 |
| Extend | Loss at 64 on A | 64 |
| Long | Loss at 192 on A, a higher-cost reference | 192 |

Store all predictions, the pool, the program hash and the original freeze digest before scoring. The development loss always uses the original setting. This is a retrospective analysis of archived, blinded-to-the-proposer trajectories. The original campaign freeze is the boundary for the final jobs.

## Outcomes

Compare each forecast order against mean held-out loss on the three remaining original seeds. Separately, compare against all five shifted seeds, which have independent indices and initializations. An ordering agreement earns 1, a disagreement earns 0 and a tied prediction earns 0.5. Exclude target ties. Absolute differences at or below 1e-12 count as ties.

The contrasts are corrected minus short, extend minus replicate, extend minus short, replicate minus short, and long minus extend. Report the fraction of comparisons improved and worsened, the mean change in concordance, and a paired percentile interval by resampling whole blocks. Each block contributes its average over informative recipe pairs and seed orders. The 20 rotations share data. They are not independent repetitions. The measured durations of two partial trajectories may differ even when the update count is equal. No additional training, new test claim or policy selection is attached to this analysis.

```sh
python3 scripts/horizons.py evidence/bytes evidence/horizons --verify
```
