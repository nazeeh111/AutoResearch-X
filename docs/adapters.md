# Connect a project

## The boundary

Use a trusted AutoResearch-X checkout, a plan you reviewed and an absolute or relative path to a local Git repository. The repository itself is read at a commit. The controller reads the declared blob without running its source. The working copy may contain unrelated changes. Public exports include the original blob and its context, so select a redistributable file and review an export before publishing.

An editable JSON file supplies named scalar choices. A Python file supplies literal assignments through the `external` evaluator. Each editable Python name must have one unambiguous, top-level assignment. The patcher changes only its UTF-8 literal spans. Nested structures, calls, statements and imports cannot be proposed. For a wider algorithm space, represent the program using a bounded grammar and interpret it in your evaluator. A controller that runs arbitrary candidate code alongside protected labels would invalidate this design.

Inspect a plan without changing the target.

```sh
python3 -m arx inspect examples/dispatch/plan.json
python3 -m arx run examples/dispatch/plan.json --repo . --seed 418 \
  --evaluator examples/dispatch/evaluate.py --agent examples/dispatch/agent.py \
  --out runs/shop
python3 -m arx explain runs/shop r000-arx
```

The [priority function](../examples/dispatch/priority.py) assigns a shop job a priority from its age, duration, deadline slack and importance. The trusted [evaluator](../examples/dispatch/evaluate.py) tests a fixed simulation with a higher arrival rate and a new weight distribution in the transfer setting. Try a higher or lower penalty in a separate development study. An edit can improve the incumbent yet miss the fixed quality target.

For an approved result, request a patch. The command refuses an unconfirmed candidate or a changed base file. Verify the output locally before deciding to apply it.

```sh
python3 -m arx patch runs/shop r000-arx --repo . --out runs/shop.patch
git apply --check runs/shop.patch
```

## Evaluators and agents

An external evaluator is an operator-trusted Python executable. The worker starts it with Python isolation, no user site packages and a fresh working directory. It reads one JSON object per line and flushes one object with a finite numeric `score` per response. Extra response fields are rejected. Each input provides `task`, `recipe`, `device`, `threads`, `seed`, `start`, `end`, `quantum`, `horizon` and `split`. An extension receives `previous_score`. Process the half-open interval [start, end) and return a cumulative score at end. Use the seed for deterministic inputs, never fit to the test results. The evaluator owns data generation, quality scoring and its dependency validation. Its source hash is checked on resume. Use `--fresh-worker` when a process cannot reset its own mutable state.

A custom `--agent` also reads JSON lines and flushes replies. It sees the permitted space, parent, objective, eight suggested choices and up to 32 development observations. Use *one* of the following reply formats.

```json
{"logits":[2.1,0,1,0,-1,1,2,0],"tokens":0}
```

```json
{"candidate":{"RATE":100.0,"SIZE":1.0},"hypothesis":"Prioritize value per minute","tokens":0}
```

A direct candidate overrides slate selection for explore and branch actions. Unspecified keys are inherited from the parent. Use a ranking response to let the controller combine the prior and actor scores. A standalone extension or replication needs no model call. Multi-method comparisons request a rank every slot, including forced actions, and account for the extra expense. Token counts from a custom local agent are declarations. The controller charges the configured flat call price independently. Do not use this protocol to put unbounded pay-per-token services behind a nominal flat rate.

## Local and remote execution

From a trusted installation, `python3 -m arx worker --phase search` reads the framed worker protocol on standard input. A matching remote installation can run the built-in tasks. Install the exact same revision, provide the same pinned split files in `work/data` under the remote start directory and make the `arx` executable available in the noninteractive path. Choose the device explicitly in the plan. Invoke the normal run command with `--ssh user@host`. SSH uses batch mode and strict host key checks. Local custom evaluator scripts and SSH are mutually exclusive. Checkpoints return over the channel, and no candidate-selected pathname or command crosses it. The endpoints are trusted peers. Verify a consequential decision locally with `recompute`.

The Python API runs on a POSIX main thread because it uses signal deadlines. One writer holds a study lock. A positive price requires the total maximum across all policies and blocks to fit `max_usd`. The budget reserves a nonzero slice of the per-campaign time cap for confirmation. There is also a fixed maximum number of actions, updates and paired seeds. The timer starts before planning a slot. It covers agent and worker waits, evaluation and checkpoint storage. Scheduling delays, process termination and final receipt I/O can contribute to wall time beyond the plan. Overruns and refused work are reported separately.

## Reuse an earlier bank

Supply `--prior runs/earlier` on a new run. The earlier `study.json` and `traces/history.json` are sufficient. The importer checks the earlier ledger, development-only labels, baseline, objective, hardware, versions, evaluator, schedule and prices. It takes no input from that run's confirmation files. This is a matched calibration bank, not arbitrary document retrieval. The new study carries the source digest and a copy of the records. The analysis distinguishes prior creation from incremental execution time.

## X Factor and Repair Loop

Use `./reproduce bridges` to exercise both pinned applications against the confirmed dispatch record. It fetches the two public revisions when absent, checks the certificate and its trace, reverses the claim as a negative control and imports the spans. The result must agree with the [portable receipt](../evidence/connections.json). To work offline, supply local repositories with `--factor PATH --repair PATH`. No service credentials are needed.

[X Factor](https://github.com/nazeeh111/Z-Factor/tree/9c2f5c4f9abd347a0f647ebce7bf5388e8bce02e) is now called Z Factor. [Repair Loop](https://github.com/nazeeh111/Repair-Loop/tree/5041efc59f1b28e7fa8a379d1f5d6d25e4e9719c) exposes an offline lookup engine and a generic OTLP reader. Use these pinned tools with the offline demo.

```sh
./reproduce
python3 scripts/connect.py
python3 -m arx bridge runs/demo r000-arx --out runs/handoff
python3 work/factor/research --record runs/handoff/answer.json \
  --config runs/handoff/config.json --goal-file runs/handoff/objective.txt --run runs/checked
python3 work/factor/research --trace runs/checked
(cd work/repair && python3 -m repair_loop import ../../runs/handoff/otlp.json --summary)
python3 -m arx run examples/repair/plan.json --evaluator examples/repair/evaluate.py --out runs/lookup
```

The research certificate checks the verdict given the supplied pairs. A separate cold run checks the measurements themselves. Generic OTLP spans are deliberately unbound. They support diagnostics and confer no deployment rights. The [reverse adapter](../examples/repair/evaluate.py) calls Repair Loop's actual application on generated departure queries, shifting stale listings and page depth. It never calls a production lookup. Neither bridge sends anything to a service.

## Check a prior before spending another round

`python3 -m arx advise STUDY` reads only the original plan and calibration trace. The screen groups identical recipes, then holds out two recipes at a time. It predicts their order at the second horizon from other recipes and compares three readings, the observed short ordering, retrieval alone, and retrieval with the short residual. Predicted ties receive half credit and target ties are skipped.

The screen suggests recall only when at least eight distinct recipes and fifteen informative pairs are available and both advantages remain positive after dropping each recipe's comparisons from the tally. Retrieval must beat chance and residual correction must beat the short ordering. The screen uses up to 32 distinct recipes. This heuristic was added after the simulation pilot and never altered the registered runs. Overlapping comparisons are dependent. A favorable result at two intervals gives no assurance at a longer horizon or in a new setting.
