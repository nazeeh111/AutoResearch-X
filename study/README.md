# When is a second look worth one fewer final test?

A cheap screen can throw away the best run. Rescuing that run also uses resources that could test another candidate. This study counts both effects. The [protocol](protocol.md) and [comparison list](comparisons.json) define the analysis before the test labels are opened.

For the later study of rejected trials, see the [audit protocol](rescue_protocol.md),
[sequential guarantee](sequential_protocol.md), [single-winner test](rare.md),
[worker comparison](dispatch.md) and [complete evidence](results/rescue/).
Use `./reproduce rescue` for a short decision trace.

## Try a scheduler

From the repository root with Python 3.12 or later, run

```sh
python3 -m arx exchange --direction min
```

This requests the first measurement of 48 candidates in order. Each trial is a row in your own proposal list. Your evaluator keeps the mapping to scoped edits and the test data. Send **only** the requested score increments. For a minimization objective the interface converts the scores to higher-is-better internally.

```python
from arx import next_action


def search(measure):
    history = []
    while True:
        job = next_action(history, direction="min")
        if job["action"] == "freeze":
            return job, history
        rows = []
        for request in job["requests"]:
            values = measure(request["trial"], request["start"], request["until"])
            rows.append({"trial": request["trial"], "values": values})
        history.append({"ticket": job["ticket"], "results": rows})
```

Return one value per new unit in `(start, until]`. Persist the receipt list in trusted storage to resume with `python3 -m arx exchange --history history.json --direction min`. A ticket binds the observation request to the preceding history and model. Keep the terminal evaluator separate. Write the freeze record once, then start each selected recipe from scratch at each reserved seed. A nomination alone cannot promote a patch.

The bundled prior was fitted on tabular validation histories. Its transfer to a new task is uncertain. The default [budget](../arx/exchange.py) allows 1,527 units for search and five-start confirmations, with at least three finalists. A paired baseline needs a separate allocation. The controller counts work units. Use the [execution layer](../docs/protocol.md) or another trusted runner to bound process time and enforce the repository scope. For a new prior use [fit_exchange](../arx/calibration.py) on two disjoint sets of complete historical slates, with a stable ID per trial and an explicit historical hit label.

## Replay or retrain

The [evidence index](results/README.md) links each question to its
preregistration, freeze and outcomes. Start with the [assessor API](../docs/decisions.md)
or run `./reproduce proof --trace`. Both examples use only the standard library.

| Command from the repository root | What happens |
| --- | --- |
| `./reproduce proof --trace --train` | Refit the baseline and candidate on each required seed and check all 46 fitted states. |
| `./reproduce exchange --verify` | Verify primary results, controls, census, deadline sensitivity, regression and replication. |
| `./reproduce decoders` | Reconstruct the eight policies per decoder from the receipts. |
| `./reproduce decoders --rescore` | Score the published checkpoint pairs with independent NumPy code. |
| `./reproduce decoders --rtl` | Compile the first-seed circuits with Icarus Verilog and simulate their truth tables. |
| `./reproduce audit` | Rebuild policies and decisions for the proxy and delayed audit study. |
| `./reproduce opponents` | Rebuild parent selections, tuned Parzen choices, both rankings and all matched contrasts. |

The checks use published evidence. The last one fetches the pinned
OpenEvolve population modules if needed. Retraining uses public inputs
and can take hours. For the **complete 0.2.0 study**, run

```sh
./reproduce all
```

Use a fresh Git clone, a C++17 compiler, Node 24.14.0 and uv. The scripts
use CPython 3.12.13 with the locked [statistical](../requirements-exchange.txt)
and [training](../requirements-macos.txt) packages. You can set `PYTHON` to
the absolute path of an equivalent prepared interpreter. The measurements
used macOS on arm64, one CPU thread per training worker, with no paid APIs.
A different architecture or math library can change exact model hashes.

The command repeats archive searches, the classifier census, the regression
panel, the decoder applications and the proxy study with all eight additional
selection controls. The illustrative proof refits, circuit checks and
[earlier agent suite](../docs/reproduction.md) are separate commands.
Run it again to resume. Data, pending jobs and stage seals stay under
`work/` in that clone. Results in `study/results/` remain read-only.
Use another clone for a second run. The last step checks every panel
against the release and exits with an error on a mismatch. Run
`./reproduce compare` to [repeat just that check](repeat.md).

### Run one panel

* `./reproduce exchange --full` covers the primary archives and fresh
  classifiers, reject census and regression follow-up. Use `--prepare`,
  `--search` and `--confirm` separately to pause at the main freeze.
  `--refill` runs the regression panel.
* `./reproduce decoders --full` runs the [decoder applications](decoder.md).
  Use `--search` to stop after sealing choices and `--confirm` to proceed.
* The [proxy study](boundary.md) has a separate freeze for the
  [sequential selectors](openers.md). Follow the four stages there in order.

### Implementation

* [Input pins](sources.py) and [data licenses](licenses/) identify the exact source trees. [Development digests](dev.json) bind the training cohort.
* [Calibration](calibrate.py) estimates the forecast and the conditional retention tables. [Allocation controls](policies.py) make their own purchases from the same slate.
* [The runner](experiment.py) checkpoints complete slates. [The verifier](check.py) reconstructs the primary decision from its purchased prefixes and checks the matched budgets and finalist coverage. [Statistics](statistics.py) operates only on linked search and outcome archives.
* [Training](mlp.cpp) uses a CPU network. [Independent scoring](neural.py) reads the resulting parameters with NumPy. The secondary architecture archive can measure reversals but provides no new test labels.

The earlier [seven-policy study](../evidence/results.md) has its own versioned evidence. Its measurements and search engine remain separate.
