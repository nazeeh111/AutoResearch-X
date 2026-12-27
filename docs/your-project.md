# Bring a Git project

Start in a trusted checkout of AutoResearch-X. A project can use any language. Give the controller a tracked JSON configuration or top-level Python literals and an independent scoring program that interprets the allowed changes. No package, API key or server is needed for the example below.

## 1. Specify a measurable change

Here the goal is to lower weighted minutes late in a simulated job shop. The target repository is the current checkout. Replace `--repo .` with a local Git root and use file names relative to that root. The controller reads the committed file, so a change in the working tree has no effect.

```sh
python3 -m arx init --repo . --file examples/dispatch/priority.py \
  --field 'AGING=[1.0,0.1,0.0]' --field 'DEADLINE=[0.0,0.25,1.0]' \
  --field 'RATE=[0.0,10.0,100.0]' --field 'SIZE=[0.0,1.0]' \
  --name "Job shop" --metric "Weighted minutes late" --direction min \
  --target 20 --margin 0.01 --seconds 360 --reserve-seconds 200 \
  --quantum 4 --long 6 --seeds 5 --out runs/plan.json
python3 -m arx inspect runs/plan.json --repo .
```

Each field must include its original JSON literal, including the numeric type. Use single quotes around each shell argument. The initializer validates that all named fields exist and refuses to overwrite a plan. Set the price flags for a billed runner. A multiblock run needs a maximum spend that covers the whole study.

## 2. Verify the scoring function

Write a trusted adapter that accepts one JSON job per line and prints one finite score. Never import an untrusted target, pass a proposed value into a shell or let the candidate choose the test split. Use a context manager or a fresh worker for a mutable solver. The [worked example](../examples/dispatch/evaluate.py) computes one value per new batch and aggregates the previous result when continuing.

```sh
python3 -m arx probe runs/plan.json --repo . --evaluator examples/dispatch/evaluate.py
```

The probe starts four workers on development inputs. It repeats the baseline and checks that restoring the first result is equivalent to executing the longer interval from scratch. A CPU neural probe also compares the optimizer and weights byte for byte. Each probe is a separate measurement costing five intervals, with no model calls. It is limited by `--timeout` and the plan's unreserved time. Its cost is reported separately from future campaigns. For slower trainers increase the timeout explicitly. For a full specification see the [adapter protocol](adapters.md).

## 3. Collect prior evidence and freeze before testing

```sh
python3 -m arx calibrate runs/plan.json --evaluator examples/dispatch/evaluate.py \
  --seed 99 --out runs/pilot
python3 -m arx run runs/plan.json --repo . --evaluator examples/dispatch/evaluate.py \
  --agent examples/dispatch/agent.py --prior runs/pilot --seed 100 \
  --out runs/experiment --freeze-only
python3 -m arx resume runs/experiment --repo . --evaluator examples/dispatch/evaluate.py \
  --agent examples/dispatch/agent.py
python3 -m arx explain runs/experiment r000-arx
```

The pilot stops before searching or testing. It reports a development-only suggestion for using or withholding memory. Use `--policies schedule` to run without recall. For a controlled comparison, use `--policies fixed memory schedule arx` in advance and omit the example's direct-edit agent. Direct proposals can override slate ranking. Review the [evidence boundary](../SECURITY.md) before connecting any external task.

When the application lives in another Git repository, use the same `--repo PATH` on `init`, `inspect`, `probe`, `calibrate`, `run` and `resume`. The examples assume that the trusted evaluator and proposal program live in this checkout. They can also be absolute paths. Pass the application repository again when checking a promoted patch.

```sh
application=.  # Set this to the same Git root passed to --repo.
python3 -m arx patch runs/experiment r000-arx --repo "$application" --out runs/verified.patch
git -C "$application" apply --check "$PWD/runs/verified.patch"
```

This verifies that Git would accept the change and leaves the working tree untouched. If the paired confirmation failed, the controller refuses to export a patch.

## Python

```python
from pathlib import Path
from arx import create_plan, probe, run

project = Path(".")
plan = create_plan(
    project,
    "examples/dispatch/priority.py",
    {"AGING": [1.0, 0.1], "DEADLINE": [0.0, 0.25], "RATE": [0.0, 100.0], "SIZE": [0.0, 1.0]},
    name="Queue",
    metric="Weighted minutes late",
    direction="min",
    target=20,
    margin=0.01,
    seconds=360,
    reserve_seconds=200,
)
options = {"evaluator": "examples/dispatch/evaluate.py"}
print(probe(plan, project, options=options))
print(run(plan, project, "runs/python", options=options)["r000-arx"])
```

[Search a packing algorithm](packing.md) · [Check a prior](adapters.md#check-a-prior-before-spending-another-round) · [Run a pinned panel](reproduction.md)
