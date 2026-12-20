# When is a second look worth one fewer final test?

A cheap screen can throw away the best run. Rescuing that run also uses resources that could test another candidate. This study counts both effects. The [protocol](protocol.md) and [comparison list](comparisons.json) define the analysis before the test labels are opened.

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

## Rebuild the experiment

Run from the repository root on macOS or Linux with Git, a C++17 compiler, Node 24.14.0 and either uv or the locked [Python environment](../requirements-exchange.txt).

```sh
./reproduce exchange --full
```

This downloads the pinned public inputs and trains real models locally. No API or paid service is involved. It can take hours. Use `--prepare`, `--search` and `--confirm` separately to pause at the global freeze. Run the same command again to check completed work and resume pending slates. The study uses `work/v2/` inside this clone. Use another clone for a separate run. To use an existing interpreter set `PYTHON=/path/to/python`.

* [Input pins](sources.py) and [data licenses](licenses/) identify the exact source trees. [Development digests](dev.json) bind the training cohort.
* [Calibration](calibrate.py) estimates the forecast and the conditional retention tables. [Allocation controls](policies.py) make their own purchases from the same slate.
* [The runner](experiment.py) checkpoints complete slates. [The verifier](check.py) reconstructs the primary decision from its purchased prefixes and checks the matched budgets and finalist coverage. [Statistics](statistics.py) operates only on linked search and outcome archives.
* [Training](mlp.cpp) uses a CPU network. [Independent scoring](neural.py) reads the resulting parameters with NumPy. The secondary architecture archive can measure reversals but provides no new test labels.

The earlier [seven-policy study](../evidence/results.md) has its own versioned evidence. Its measurements and search engine remain separate.
