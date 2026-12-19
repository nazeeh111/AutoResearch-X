# A search that changed on a fresh launch

A frozen candidate reproduced exactly. Launching the search again could still yield a different candidate.

In the original Repair Loop panel and a fresh run on the same inputs, 13 of the 14 campaigns returned identical nominations and paired scores. All 14 verdicts agreed. In the second block of the archive control, the original and repeat first diverged at `s008`. OpenEvolve's sampler chose `s000` in one run and `s004` in the other. The final recipes scored 0.35694 and 0.62639 in mean answer accuracy. Each cleared the improvement rule. Treating verdict agreement alone as successful reproduction would have hidden the difference.

| Check | What it tests | Result |
| --- | --- | --- |
| [Recorded replay](../evidence/repair/traces/r001-openevolve.json) | Redo search logic using recorded proposal logits and archive draws | Original decision recovered |
| [Clean recheck](../evidence/rechecks/repair/r001-openevolve/readback.json) | Evaluate the original frozen pair for ten starts and two roles | All 20 scores exact |
| [Fresh launch](../evidence/reproduction/repair-repeat/) | Start again with the same controller, model, plan and seeds | One changed nomination |
| [Original sampler](../evidence/reproduction/draws.json) | Sample the same eight-job prefix 32 times with the same seed | Three parent and inspiration combinations |
| [Updated launch A](../evidence/reproduction/ordered-a/) and [B](../evidence/reproduction/ordered-b/) | Repeat the full panel with different Python hash seeds | 464 matching job records per launch after excluding resource measurements and their dependent seal digests |

## Cause and correction

The pinned [OpenEvolve program database](https://github.com/algorithmicsuperintelligence/openevolve/blob/96550a8c5d567ae074842db13bcab5c59ef30b80/openevolve/database.py#L2313) assigns new identifiers to migrated programs. Seeding the policy's pseudo-random draws does not control those identifiers. Iterating an unordered set of identifiers can associate a given random index with a different program. Fixing only the Python hash seed still left multiple outcomes.

New studies use version 3 of the measurement code. The [local adapter](../arx/population.py) keeps archive and island membership in insertion order and gives each migrant an ordinal identifier and a logical timestamp. The change is scoped to a single ephemeral database. The upstream implementation remains unchanged on disk. The new adapter returned the same parent and inspirations in 64 draws across Python hash seeds 0 and 126.

We next ran two complete seven-policy, two-block lookup panels. All nominations froze before confirmation. In the [comparison](../evidence/reproduction/comparison.json), both normalized job digests agree. The normalizer excludes wall and cost fields, peak process memory and the time-dependent seal value. It retains every job ID, action, recipe, archive draw, observation, seed and score. It also verifies each original ledger and cost record. This regression addresses one source of nondeterminism on the tested build. Different model kernels, runtimes and data versions can still change a new search.

## Reproduce the distinction

```sh
python3 scripts/repeatability.py
python3 -m arx verify-recheck evidence/repair r001-openevolve evidence/rechecks/repair/r001-openevolve
```

Install the comparison dependencies to perform a new draw experiment. It uses the pinned historical controller and the current one. The results for the historical sampler can vary.

```sh
python3 -m pip install '.[compare]'
python3 scripts/repeatability.py --exercise runs/new-draws.json
./reproduce fresh repair --out runs/historical
./reproduce fresh repair --current-controller --out runs/ordered
```

The original panels used versions 1 and 2. Their reported results were not replaced or pooled with the regression runs. The current reader accepts those exact source digests for historical verification. Continuing a partially completed old run requires the recorded controller and matching environment. New experiments record their own version and the population ordering convention.
