# Run a search with a protected final test

The controller can screen small edits to a Git repository, continue the
promising ones, fund another look at an early rejection and return a diff
only after it survives longer runs.

## Inspect a completed example offline

With Python 3.12 or newer in the repository root, run

```sh
python3 -m arx status study/results/packing
python3 -m arx explain study/results/packing 0
python3 -m arx replay study/results/packing
python3 -m arx replay study/results/packing --trace 0
python3 -m arx export study/results/packing --out packing.html
```

The [saved example](../study/results/packing/) optimizes a rule for placing
items in bins without seeing the future. Open the HTML file to inspect
the development curve, cost breakdown, hypotheses, exact edits, and ten
paired outcomes per nominee. Choose a trial in **Frozen nominations**.
The dollar rate in this example is zero.

The first passing [edit](../study/results/packing/patches/trial-0.patch)
lowered mean excess bins from 1.100 to 1.017 on the original streams and
from 1.317 to 1.233 on a shifted size distribution. It missed the target of
1.1 in the second setting. Three of four finalists passed the improvement
rule. The drawn challenge, trial 44, did not. An [independent test](../tests/test_packing_proof.py)
applies each qualifying diff to the actual packer and checks all 1,920
streams used for the baseline and the three qualifying programs.

## Try the same experiment

```sh
python3 -m arx inspect examples/packing/exchange.json --exchange
python3 -m arx search examples/packing/exchange.json \
  --repo . --evaluator examples/packing/evaluate.py \
  --out runs/packing --audit --reclaim
```

The inspection prices the whole campaign before launching any workers.
The default profile reserves 40 to 70 confirmation jobs, including the
shared baseline. To pause at nomination, add `--freeze-only` to the
search command. Continue from that freeze or a checkpoint with

```sh
python3 -m arx resume runs/packing --repo . --evaluator examples/packing/evaluate.py
```

Resume reuses the recorded edits in their original order. It checks
the Git blob, runtime, worker options, model, paid receipts and any
existing freeze. It never asks an agent or sampler for a replacement
roster. Supply the original evaluator and worker options. The Python
equivalent for the packing example is

```python
from arx import resume_exchange

result = resume_exchange(
    "runs/packing", options={"evaluator": "examples/packing/evaluate.py"}
)
```

Use `python3 -m arx status runs/packing` to see the completed jobs and
remaining training budget, `python3 -m arx serve runs/packing` on a host with
loopback available or `python3 -m arx watch runs/packing --out runs/view`
to write a local dashboard. Keep the run directory private. Publishing
it can expose recipes, agent text, and source code.

## Train a byte decoder or synthesize a truth table

The [byte](../examples/nanochat/exchange.json) and [trace-to-RTL](../examples/rtl/exchange.json)
plans use the same edit scopes and horizons as the paired decoder study.
These commands launch **new** searches. The CLI uses separate seed
streams for the two settings. The [registered study](../study/decoder.md)
shares a seed across settings and compares eight predeclared policies.
Use `./reproduce decoders` to check those historical results.

With the [pinned training environment](../requirements-macos.txt), run

```sh
python3 scripts/prepare.py text
python3 -m arx inspect examples/nanochat/exchange.json --exchange
python3 -m arx search examples/nanochat/exchange.json --out runs/byte-search \
  --seed 17 --audit --reclaim --freeze-only
python3 -m arx status runs/byte-search
python3 -m arx resume runs/byte-search
python3 -m arx replay runs/byte-search
python3 -m study.recheck runs/byte-search
```

For the generated circuit task substitute `examples/rtl/exchange.json` and
a different output folder. It does not use the text preparation step.
Choose one visible accelerator by setting `hardware.device` to `cuda` in a
copy of the plan and setting `CUDA_VISIBLE_DEVICES` for the worker. Use
a compatible build of PyTorch on that host. The supplied plans run on
one CPU thread. The runner refuses an unavailable device.

Both plans reserve five seeds per setting, use 48 proposals and cap active
execution at six hours, including a four-hour reserve. Budget about 3 GB
for the checkpoint payload plus data, logs and temporary files. A byte
unit buys four optimizer updates, an RTL unit three. An uninterrupted
campaign pays 3,542 units. Local prices are zero. Set operator rates and
a matching cap before using a rented host. No service is provisioned.

## Inspect both command-line runs

Seed 17 gave four slots after 1,142 search units in each application.
The remaining 2,400 bought ten matched baseline starts and forty candidate
starts. A final test uses a new optimizer state, even when the same
candidate ran for many steps during search.

| Run | Result | Charged time | Independent check |
| --- | --- | ---: | --- |
| [Byte decoder](../study/results/byte/recheck.json) | All four passed, including audited T45. The first was [T18](../study/results/byte/patches/trial-18.patch). | 1,665.0 s | 50 checkpoint scores within 4.19 × 10⁻⁸ bits |
| [Lookup tables](../study/results/rtl/recheck.json) | 23 attempts, no promotion. Nine remaining comparisons went to diagnostics. | 1,404.4 s | 50 checkpoint scores within 2.79 × 10⁻⁷ bits |

T18 reduced mean loss from 3.540 to 3.402 bits per byte on the original
text and from 3.554 to 3.438 on the shifted test. The smallest gain was
0.0813. The [byte freeze](https://github.com/nazeeh111/AutoResearch-X/commit/b924f2119a02f15445c553618f2ec54286d6b7b2)
and [circuit freeze](https://github.com/nazeeh111/AutoResearch-X/commit/ef306a87118b01e1195c8441f5eba4e7eff3ad10)
precede these checks. These runs exercise the software on familiar tasks.
They do not extend the eight-policy experiment's sample.

The first byte resume exited after 0.97 s before any test work. The
sampler rebuilt its list after the JSON writer had sorted field names.
Repeating the original search command with its original plan continued
from the identical freeze. [The fix](https://github.com/nazeeh111/AutoResearch-X/commit/169582e5ab8cf1300daed8bc6a858d586ba6c39c)
reuses the recorded list and was exercised on the completed byte search
and the frozen circuit run. The refused launch is outside the table's
decision clock.

`study.recheck` needs the complete local run, the source text for byte
prediction and the pinned training environment. It replays the allocation
and independently scores the terminal weights in NumPy. The byte and
circuit checks took 25.13 and 7.20 additional seconds. The release includes
the scores and checkpoint digests. [An offline test](../tests/test_cli_records.py)
reconstructs the order, draw, queue, winners and patches without local
weights. To inspect archived weights, see the [separate application
study](../study/results/decoders/checkpoints/).

## Bring a repository

1. Commit a JSON configuration or a small program with editable scalar
   constants. Copy [the plan](../examples/packing/exchange.json) and set
   the relative file path, allowed values, metric, direction, threshold,
   hardware, training quantum and limits. Include the baseline value of
   every editable field. Use `--revision` with a full commit ID to pin a
   specific version. Resume pins the original commit.
2. Provide a trusted operator-owned [evaluator](../examples/packing/evaluate.py).
   The evaluator reads one JSON job per line and writes `{"score":1.0}`
   followed by a newline. Flush after each job. It owns the data and splits.
   For continuations, `start` is exclusive, `end` is inclusive and
   `previous_score` is the cumulative score through `start`. A fresh
   confirmation starts at zero. Return the complete score through `end`.
   Never import untrusted candidate code. The sample interpreter first
   checks the feasibility of every assignment.
3. Optionally pass `--slate proposals.json` to consume an agent's proposed
   edits in order. The default model needs 48 distinct nonbaseline entries.
   Each entry has the shape
   `{"changes":{"A":"gap"},"hypothesis":"Favor small remaining gaps."}`.
   The controller rejects any undeclared field, out-of-scope value or
   duplicate. Without a file it samples uniformly without replacement.
   Use `--model` for a fitted scheduler and `--attributes` for numeric
   proposal descriptors if that model requires them.
4. Use a new output directory and run `arx search` with the new paths.
   Search and confirmation run in separate worker processes. The built-in
   evaluators also accept `--ssh HOST` for a trusted runner with the same
   package and pinned data. A local custom evaluator and `--ssh` cannot be
   combined. A trusted Python worker is not a security sandbox.

The [original campaign engine](protocol.md) also supports a proposer
called after each trial. The exchange experiment holds the proposals
constant so it can measure allocation decisions separately.

## Understand the bill

The shipped model was trained on past tabular validation trajectories.
Its forecasts may fail on your workload. Use `history=0` in the plan
and supply your own fitted model when you have complete, disjoint prior
slates. The [Python API](../study/README.md) can issue individual
measurement requests to another trusted execution system.

In `arx search` the search limit counts training quanta including both
development seeds. A profile with total paired budget B, horizon H,
s starts per setting and minimum reserve R requires a search cap of at
least 8 + 2(B − R). The default uses B = 1,527, H = 48, s = 5 and
R = 720. This needs at most 1,622 search units. It spends eight on baseline
reproduction and always leaves at least three full candidate tests.
The complete campaign costs 8 + 2(B + sH) = 3,542 units, including
confirmation of the shared baseline.

Time limits also apply. A fixed number of seconds is protected from
search. The clock accounts for active controller work, worker calls,
evaluation, policy inference and durable receipts up to the decision.
Process startup, final export and later read-only replay are separate.
A supplied roster is charged its declared per-proposal price. The
controller cannot observe the external agent's actual cost. No inference
fee is assigned to the seeded sampler. An interrupted dispatch can incur a
conservative recovery charge. A timeout or invalid result cannot qualify
a change.

The optional `--audit` flag randomizes only the last test, before the
freeze. It uses the [one-slot rule](../study/census.md). The reported
`audit_estimate` is a contribution to an average over independently
randomized slates. It can be negative or exceed one. Avoid treating it
as a probability for a single campaign. Without the flag, all test slots
follow the scheduler's ranking.

The optional `--reclaim` flag freezes a backup order with the nominations.
Buy both baseline panels first. For each trial, alternate fresh original
and shifted pairs. One gain at or below the margin already rules out an
edit. The trusted assessor can spend unneeded pairs on a backup, starting
only when it can afford all remaining evidence even if the backup passes.
Unused comparisons measure rejected trials for diagnosis. A partial
rejection reports its first failing pair and cannot emit a certificate.
No rejected candidate can return to the proposer with a test score.

With both flags the drawn candidate has the same protection as the other
original nominees. In the example, the last draw failed immediately.
Nine remaining comparisons could not cover the ten required for a backup.
Every candidate that would pass the original rule still completes, assuming
deterministic measurements, equal comparison cost and sufficient wall time.
The [queue experiment](../study/refill.md) adds a separately reserved,
double-length replication step for its regression panel. The general CLI
uses the margin in the supplied plan and its original two settings.

The controller never applies a patch. It lists all passing edits and
selects the first passing nominee in the original frozen order. Failure
on even one pair disqualifies an edit. Code identity, model, ledger and
receipt checks assume a trusted operator. Pin the freeze in an independent
store before evaluation for a public study.

## Verify a handoff

To recover a confirmed patch without changing the working tree, run

```sh
python3 -m arx patch study/results/packing 0 --repo . --out packing.patch
python3 -m arx bridge study/results/packing 0 --out runs/packing-packet
./reproduce bridges --exchange
```

The first command checks the original Git blob. Trial 44 fails the gate,
so the same command with 44 refuses to write a patch. The second exports
only the paired evidence for trial 0 and a minimal timing trace of the
whole campaign. The third fetches the two pinned public tools, checks
the X Factor verdict and trace, then imports all 1,188 job spans into
Repair Loop. The [receipt](../study/results/connections.json) records
both revisions. The [negative control](../scripts/check_connections.py)
keeps the scores fixed and reverses the claim. It must return
`unresolved`, so the incorrect verdict earns no certificate. The
original verdict and its trace must both return `verified`. Neither
tool can promote an edit. The certificate
checks the decision given the scores. Applying the three patches to
the bundled program and running the streams tests the scores themselves.
