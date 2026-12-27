# How to audit the trials you rejected

Use an audit when a short run is informative enough to rank ideas, but a
long run could still change the decision. Start from **one frozen list**.
The list can come from an agent, a learning-curve model, an engineer or
the discarded rows of an autoresearch log.

[Try a blind choice](https://nazeeh111.github.io/AutoResearch-X/rescue.html) ·
[Plan a budget](https://nazeeh111.github.io/AutoResearch-X/rescue.html#budget) ·
[Inspect the evidence](../study/results/rescue/) ·
[Read the proof](../output/pdf/rescue.pdf)

## Try the complete example

From a Git checkout with Python 3.12 or later, run

```sh
./reproduce rescue
python3 -m examples.packing.retest --out runs/retest --freeze-only
python3 -m arx rescue status runs/retest/audit
python3 -m examples.packing.retest --out runs/retest
python3 -m examples.packing.retest --out runs/retest --verify
```

The first command follows two recorded decisions. To retrain the featured
recipe and its baseline, use `./reproduce rescue --refit`. It verifies
the 12 independent state digests and scores and saves the states under
`work/v3/mux6`. The packing commands make a new random draw. They test edits to a packing program on generated
item streams. The trusted evaluator interprets a restricted recipe and
checks every assignment. It measures the number of extra bins above a
volume lower bound. A candidate must reduce that average by more than
1% on **each** of six checks, including three with a new item distribution.

Run the same command after an interruption. This particular evaluator
is cheap and deterministic. On resume it recomputes the reference, the
committed prefix and any pending response before accepting more work.
Include this verification work when pricing a restart. Each qualifying
recipe produces a patch in your run folder. A failed comparison stops
that recipe. If none qualifies, keep first fit. For the exact published
draw run

```sh
python3 -m examples.packing.retest --out study/results/rescue/packing --verify
```

## Choose the budget before looking at results

Decide what would be unacceptable to miss. Suppose a trial qualifies only
after passing six specified starts or environments. Missing even one
possible winner and missing an entire group of five are different risks.

| Rejected trials | Minimum winners present | Fixed sample reserve | Sequential reserve |
| ---: | ---: | ---: | ---: |
| 20 | 1 | 114 | **73** |
| 20 | 5 | 54 | **33** |
| 102 | 1 | 582 | **345** |
| 102 | 25 | 66 | **40** |

These are worst-case **paired checks reserved** at a 5% miss limit.
The limit covers the event of finding zero winners when at least the
stated number exist. It does not guarantee finding every winner. Costs
for the initial search, baseline, inference and evaluation infrastructure
are separate. A smaller reserve need not mean a faster run.

For example, the [upstream validation log](upstream.md) contains 102
discards. Run a quote against your own tab-separated log with

```sh
python3 -m arx rescue plan results.tsv --misses 1 --checks 6
```

For TSV input the importer ignores the description, excludes crashes
and kept changes, and prioritizes lower validation bits per byte. Repeated
or ambiguous commit IDs are rejected. The log remains local. The command
does not fetch commits, execute code, or infer a long-run gain. Before a
live draw, ensure you have reproducible copies of **every** candidate.
If a discarded commit is missing, fix the pool and recalculate the budget
before freezing it.

## Connect a trusted evaluator

A JSON list accepts any ranked candidate IDs. Use immutable revisions
or a mapping to frozen artifacts. A simple four-candidate exercise follows.

```sh
mkdir -p runs
printf '%s\n' '["a","b","c","d"]' > runs/pool.json
printf '%s\n' '{"test":"loss-v1","direction":"min","relative":0.01,"checks":["seed-1","seed-2"]}' > runs/rule.json
python3 -m arx rescue plan runs/pool.json --misses 1 --rule runs/rule.json --out runs/audit
```

Replace the sample test name with a digest of the fixed evaluator,
baseline, candidate mapping, seeds, horizon and data splits. Keep the
test worker, funding and journal outside the candidate workspace.
`--budget` caps the individual paired comparisons. Without it the
planner uses the minimum. Alternatively `--slots` fixes a batch of
whole tests. Use `--risk 0.01` for a 1% limit.

1. Retain the returned `seal` and journal `head` in an independent store.
   Hand the assessor **only** the next job. It identifies a trial, a
   check and a ticket. Never let the proposer read the assessment log.
2. Run the fixed comparison. The assessor writes a JSON response such as
   `{"ticket":"<issued ticket>","baseline":0.81,"candidate":0.77}`.
   Use one reference value per check across all candidates. Decimal
   scores are compared strictly against the relative margin times the
   absolute baseline. `direction` accepts `min` and `max`.

   The reader rejects JSON numbers that lose decimal precision in the
   journal. This covers the margin, scores and reloaded receipts.
   For high-precision data, supply exact integer scores with a common
   multiplier and keep that multiplier fixed across all checks.
   A precision error leaves the ticket pending. Re-encode the original
   measurements without running the experiment again. For journals made
   before this validation was introduced, verify scores against the
   original response bytes. Rounding in an older record cannot be reversed.
3. Send the response with `python3 -m arx rescue record runs/audit response.json`.
   Store the new head externally. Read the outstanding request with
   `python3 -m arx rescue status runs/audit`. Add `--expect HEAD` to
   compare against your retained head. Keep each ticket idempotent at the
   worker. A status query never spends another check.
4. A missing result leaves a pending request. If a job consumed its
   allocation without a valid measurement, record
   `{"ticket":"<issued ticket>","failed":true}`. This ends the audit as
   incomplete without a statistical certificate. Never turn a timeout
   into a negative result or silently fund a second attempt.
5. A full audit returns `complete` with the qualified IDs and a confidence
   limit on how many winners remain unresolved. An optional
   [one-winner search](#stop-at-one-verified-winner) stops as soon as one
   trial qualifies. Retain all receipts. No journal entry applies an edit
   or proves the evaluator itself trustworthy.

The core CLI has no external dependencies. It enforces ticket order and
the number of accepted checks. A trusted operator must meter actual
processes, memory, inference and dollars. For integrated execution and
edit isolation use the [Git search runner](exchange.md) and its
[trust boundary](../SECURITY.md).

## When the ranking is unreliable

By default a sequential audit protects as many top ranks as its risk
limit allows. With enough budget this can preserve the entire ranking.
If the score is unproven or tends to reverse, add `--uniform` when
planning. It removes all mandatory priorities. The required reserve
stays the same, and the random order is independent of the cap.

```sh
python3 -m arx rescue plan results.tsv --misses 1 --checks 6 --uniform
```

In Python, use `UniformAudit` in place of `SequentialAudit`. You can pair
it with `find_one`, or add `--stop-on-first` on the command line. For a live
draw, supply the rule and output directory in place of `--checks`.
The CLI keeps `--uniform` separate from fixed samples and priority dispatch.

What does a random order buy? Under the [paper's assumptions](../output/pdf/rescue.pdf),
the serial order minimizes the worst-case expected number of checks to
any specified discovery count. For 20 trials with one winner and six
checks each, that mean is at most 39.25 checks if you can run to
success. A control that shuffles candidates but buys six checks even
on a failed trial averages 63. Actual costs depend on which checks fail.
A useful priority can beat the random order on a particular task.
The worst-case result concerns equal-cost checks and a fixed set of
outcomes. It gives no license to choose a confidence limit after watching
the results.

## Stop at one verified winner

When you only need one patch, choose `--stop-on-first` **before** drawing
a sequential audit. Use `--misses 1` to protect even a solitary winner.
With the example pool and rule above, a separate run would start with

```sh
python3 -m arx rescue plan runs/pool.json --misses 1 --rule runs/rule.json \
  --out runs/one --stop-on-first
```

For an end-to-end example including the evaluator, run

```sh
python3 -m examples.packing.retest --out runs/one-patch --stop-on-first
python3 -m examples.packing.retest --out runs/one-patch --verify
```

The setting is part of the seal. On the first trial that passes **every**
check the CLI returns `target_met`, its ID in `qualified`, and no next
ticket. The Python equivalent is `find_one(design, passes)` from `arx`.
Both stop before visiting any further priority rows. Count the untested
rows as `unresolved`. There is no `remaining_upper` estimate on success.
The full audit is still the default when you want several winners or a
limit on how many remain.

If there is no success, the procedure buys exactly the same checks as the
full serial draw. The probability of finding none and the required reserve
are therefore unchanged. A finished miss returns `complete` and the usual
count bound. A failed measurement still returns `incomplete`. Use this
mode with one worker in the original draw order, without `--slots` or
`--prioritize-funded`.

[Replaying the 189 timing draws](../tests/test_find_one.py) in serial
order illustrates the trade-off. Stopping on the first success would
have bought 3,451 of 6,542 candidate checks (431,808 of 952,128 training
units). The same 82 searches succeeded, but the count of confirmed recipes
fell from 509 to 82. This is a retrospective calculation on recorded cells.
The 149,184 shared reference units, prior search and setup are separate.
It measures neither wall time nor new discoveries.

## Python API

```python
from arx import SequentialAudit


def audit(priority, evaluator):
    # 'priority' and the results for each (trial, check) must be fixed.
    design = SequentialAudit(len(priority), checks=6, misses=1)
    print(design.describe())
    result = design.run(lambda i, j: evaluator(priority[i], j))
    return [priority[i] for i in result["qualified"]], result
```

The callback must return an actual Boolean. Both indices start at zero.
For an advance commitment to ten full tests instead, pass
`RescueDesign(20, 10, 5)` and a callback to
`audit_rejects(design, 6, callback)`. Its confidence limit uses only
the initial sample, then subtracts all verified winners. The sequential
rule instead derives its limit at the chosen check cap.

## Run in parallel

`run_funded` uses a fixed draw and a common reserve. It can run trials
in parallel without buying a single extra comparison. With four workers
it issues at most four calls at once and only one check at a time for
a particular trial. Here is a complete example with a deterministic test
stand-in. Replace `passes` with your trusted paired comparison.

```python
from arx import SequentialAudit, run_funded


def passes(trial, check):
    # In this example only trials 4 and 17 pass all six checks.
    return trial in {4, 17} or (trial + check) % 6 != 0


design = SequentialAudit(size=20, checks=6, misses=1)
result = run_funded(design, passes, workers=4)
assert result["used"] <= 73
print(result["qualified"], result["remaining_upper"])
```

The default takes trials in admission order. Set `prioritize=True` to
dispatch the best ranked fully funded trial first. This can change time
to the first confirmation. Both schedules buy the same cells **on a
given draw**. Calling either function a second time creates a new draw.
Do not rerun a live audit to improve its result.

The worker must isolate each restart and make safe concurrent calls on
distinct trials. Data, the paired baseline and every pass criterion must be
fixed before dispatch. Threads help when waiting on independent workers or
calling native code. Sharing one GPU across four jobs can exhaust its
memory. For one accelerator use one worker unless you have measured
safe capacity. Bill any outstanding work if a callback raises. An exception
ends this in-memory audit without a certificate.

For durable single-worker assessment, add `--prioritize-funded` when
freezing a sequential CLI audit. In this mode `admission_order` records
the random draw. The `next` ticket reflects the actual dispatch order.
See [how the reserve works](../study/dispatch.md) and
[what was measured](../study/results/rescue/README.md).

## When the guarantee applies

The matrix of pass/fail outcomes must be fixed before the draw. Freeze
random seeds and protocols, isolate each restart, and ensure running
one check does not change another. Each check must be equally priced
and individually necessary. Randomize once. Never redraw to get a more
promising order or use the bound at an arbitrary earlier stop.

The algorithm first resolves as many high-priority candidates as it can
guarantee under the chosen risk. It shuffles all remaining candidates
and shuffles the required checks separately within each candidate.
After a necessary failure it puts the unused checks back into the budget.
Even if a loser fails just one of six checks, that failure appears in
position 3.5 on average. The proof uses the distribution of the sum of
these costs, including unlucky draws.

An average-score criterion that can forgive one bad pair, variable
prices, a changing candidate pool or an evaluator that can leak labels
requires a different analysis. The limit applies to one completed audit.
It gives no posterior probability for a particular recipe. Across
multiple audits, allocate a joint error allowance before starting them
if you need a simultaneous statement.

## Reproduce the studies

The short replay needs Python 3.12+ and the Git checkout. For numerical
reproduction use CPython 3.12.13, [the pinned Python packages](../requirements-exchange.txt),
Git, Node 24.14.0 and a C++17 compiler. With `uv` on your path the script
can prepare the Python environment. For an existing environment, set
`PYTHON` to its interpreter. Run these commands from the repository root.

| Command | Scope |
| --- | --- |
| `./reproduce rescue --refit` | Refit six pairs on MUX6 and validate the saved states in `work/v3/mux6`. |
| `./reproduce rescue --verify` | Verify both public censuses, archived rankings, clock records, earlier repeat receipts and worker comparisons. This refits the two rankers from previous results. |
| `./reproduce rescue --train` | Refit the published candidates and references, regenerate both archive projections, compare scientific digests and run the timed schedules again. |
| `./reproduce rare --train` | Repeat just the ten-table experiment using the previous census as history. |
| `./reproduce workers` | Check measured cells, scores, state hashes, worker limits, verdicts and timing statistics against the two published censuses. |
| `./reproduce workers --train` | Repeat the four-worker timing tests with one thread per worker. |

Training and refitting can fetch pinned public inputs from GitHub. Verification
uses local records after dependency setup. The raw tables and fitted
PMLB models stay local. The new audits checkpoint each completed group
and retain hashes of the training states. A full run uses the existing
`work/v2` input cache and writes new records under `work/v3`. Start a
fresh checkout for an independent repeat. Rerunning a completed campaign
checks existing work. No redraw or reinterpretation of receipts is allowed.

For an interrupted campaign, use the same command and directory. A started
group without a completed result is charged at its upper bound. The
program compares the completed groups to the published measurements
and reports the **total local charge** including interrupted work.
For example, an interrupted group of 25 recipes at six starts of 192
units adds 28,800 units even when its retry matches exactly. Keep the
charge journals beside the results. The timing experiment stops on an
unresolved charge to avoid mixing retries into elapsed times. Resolve
incomplete measurements separately.

The measured platform was an arm64 Mac using Apple clang 21.0.0. The
reproduction check requires exact digests. Another compiler or math
library can change the last bits. Report the first mismatch and retain
your receipts. A repeat of the same labels is a reproducibility check.

The complete command can take hours. For a low-storage check use
`./reproduce rescue` or `--refit`. The older `./reproduce all` additionally
needs the decoder training stack and several gigabytes for optimizer
states. The [earlier study](../study/README.md#replay-or-retrain) documents
its separate commands and input dependencies.
