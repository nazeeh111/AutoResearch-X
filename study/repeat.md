# Repeating a complete run

A separate [Git snapshot](https://github.com/nazeeh111/AutoResearch-X/commit/5045ca5baef3fa99239192285a1369ae5e7f2f92)
pins the original archive, classifier, regression and decoder experiments.
The repeat starts without a work directory, on the same machine and
software stack. Run `./reproduce all` to fetch the inputs, refit the
priors, repeat the searches, refreeze, retrain and reevaluate. This includes
the development replay, both decoder studies and the later proxy panel. Run the same command
again after an interruption. Each stage verifies what it will reuse.

The question is reproducibility under identical inputs. This check
adds no independent tasks, labels, proposals or seeds. Do not pool its
measurements with the originals for inference. It cannot resolve whether a
method generalizes outside the study.

Compare all of the following in order.

1. Fitted models, the 1,514 primary slates, paid prefixes, nominations and
   audit draws. Verify each site's own chain of digests before comparing
   the underlying decisions. Timestamps and resulting receipt identifiers
   legitimately differ.
2. Archive endpoints, prospective scores, state hashes and outcomes,
   including every reject. Check the stopping-rule variants and the
   allocation resulting from each registered regression queue.
3. The two decoder searches and confirmations, job by job. Include the
   initial and final checkpoint digests, seed, curve, independent score,
   measured target count and promotion. Compare the normalized state
   trajectories under uninterrupted versus segmented training within
   each run.
4. Account separately for the cost and time of the repeat. Matching a
   prior decision does not imply comparable elapsed seconds. Report the
   first inconsistency by layer before interpreting any smaller difference.

## Check your run

The last stage of `./reproduce all` verifies all 22 groups of records
against the release. To repeat just the comparison, or to check the
output of a different checkout, run one of the following commands.

```sh
./reproduce compare
./reproduce compare --work /path/to/other/work/v2 --out runs/comparison.json
```

The [comparator](repeat.py) reads the published and local records in
place. It can fetch the pinned OpenEvolve selector if it is absent.
It rebuilds forecasts without retraining candidates. The optional
output records the matching digests and both sets of costs. It refuses to overwrite a different
report. A mismatch exits with a nonzero status. Keep both runs and
inspect the first reported difference.

The check rejects identical timed archives and verifies context bindings,
the derived tables and all 61 final-panel contrasts. It compares observations,
forecasts, prices, seed identities, paid prefixes, outcomes and state
hashes under the pinned software. Host timers, peak memory, worker
overhead and invocation IDs may differ and remain recorded separately.
A different math library, hardware family or compiler may produce a
new hash even with a negligible metric difference. Examine the first
difference before making any cross-machine reproducibility claim.

The later [proxy and sequential selection study](boundary.md) was
repeated from [its own clean checkout](https://github.com/nazeeh111/AutoResearch-X/commit/375ea8c11c91599e146ff9ac11a4be58539b1dc7).
For narrower checks, `./reproduce exchange --compare` verifies the
original 14 groups. `./reproduce audit compare` checks all historical,
screen and exam observations. `./reproduce opponents compare` checks
the sequential selectors and their funded paths.
