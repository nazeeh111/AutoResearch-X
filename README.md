# AutoResearch-X

**Find an edit on a short run. Make it earn its patch on a longer one.**

AutoResearch-X runs budgeted experiments against a Git snapshot. Give it a metric, a trusted evaluator, an edit scope and a compute budget. It reproduces the baseline, searches, freezes its choice and runs paired tests from scratch. An edit has to beat the baseline on **every seed in both settings** before the controller will export a patch.

[Bring a project](docs/your-project.md) · [Evidence](evidence/README.md) · [Reproduction](docs/reproduction.md) · [Protocol](docs/protocol.md) · [Trust boundary](SECURITY.md)

## Try it in one command

In a Git clone with Python 3.12+ on macOS or Linux, run

```sh
./reproduce
```

The offline demo runs a small simulation and replays a confirmed edit to a Python scheduling rule. It uses the standard library and Git. Run it again to verify the stored results. No keys, accelerator or package installation are required.

[![One dispatch edit improved all ten matched pairs while missing the shifted target](media/dispatch.png)](evidence/dispatch/traces/r000-arx.json)

The circled trial changed how the simulated job shop prioritizes urgent, high-value work. It improved all ten comparisons. The shifted workload still averaged 32.40 weighted minutes late against a target of 20. [Inspect the edit](evidence/dispatch/patches/r000-arx.patch) or [check its 20 fresh scores](evidence/rechecks/dispatch/r000-arx/readback.json).

```sh
python3 -m arx explain evidence/dispatch r000-arx
./reproduce evidence/dispatch --trace r000-arx
python3 -m arx recompute evidence/dispatch r000-arx \
  --evaluator examples/dispatch/evaluate.py --out runs/independent
```

## Watch a study

```sh
python3 -m arx export evidence/dispatch evidence/packing --out runs/studies.html
python3 -m arx status evidence/dispatch r000-arx --job final-00-candidate
python3 -m arx serve runs/demo
```

Open the exported file or use the [local live dashboard](http://127.0.0.1:8739/). Choose a hypothesis to see its parent, diff, learning curve, cost and confirmation seeds. Compare methods at the same simulated deadline or price. Only a verified winner offers **Save patch**. For a live file feed without a listening socket, run `python3 -m arx watch runs/demo --out runs/view` and open `runs/view/index.html`.

Working over SSH or in another terminal? Run `python3 -m arx status runs/packing --follow` while an experiment is running. Add a campaign name for the latest hypothesis, diff, curve and costs. This view reads committed jobs and exits when it verifies the decisions.

## Run a new experiment

A plan names a tracked JSON file or top-level Python literals. The target repository stays untouched. Use `--repo PATH` to read a different project. The operator controls the scorer, split selection, clock and prices. Proposed values are data. Custom agents and evaluators are trusted, so review them before use.

```sh
python3 -m arx probe examples/packing/plan.json --evaluator examples/packing/evaluate.py
python3 -m arx run examples/packing/plan.json --out runs/packing \
  --evaluator examples/packing/evaluate.py --freeze-only
python3 -m arx resume runs/packing --evaluator examples/packing/evaluate.py
python3 -m arx explain runs/packing r000-arx
```

| Workload | What can change | How a result is checked |
| --- | --- | --- |
| [Byte decoder](examples/nanochat/plan.json) | Learning rate, warmup, activation, optimizer and decay | Fresh paired starts, longer context and different text |
| [Trace to RTL](docs/trace-rtl.md) | Training a decoder to turn truth traces into Verilog lookup tables | Held-out loss, exact circuits and exhaustive simulation |
| [Packing](docs/packing.md) | A 512,000-expression family of online policies | Item coverage, capacity and independently executed code |
| [Dispatch](examples/dispatch/) | Python priority rule, custom agent | New arrivals, weights and deadlines |
| [Routing](examples/routing/) | Tour construction and improvement | Closed tours through unseen points |
| [Compression](examples/compression/) | Codec options | Byte-for-byte decompression of different text and chunk sizes |
| [Repair Loop](examples/repair/) | Search and page depth, ranking and arguments | A pinned lookup application on generated requests |
| [Crossing curves](docs/decision-study.md) | Simulated learning dynamics | Matched interventions on one decision at a time |

See [the setup guide](docs/your-project.md) for `arx init`, your own evaluator, pilot histories and the Python API. The [adapter guide](docs/adapters.md) covers direct proposals, local models, SSH workers, X Factor and Repair Loop.

## Train on one device

Use a Python 3.12 environment. The default plan runs on CPU. Select `cuda` for one NVIDIA GPU or `mps` for Metal. An unavailable device fails explicitly. The trainer uses a small causal byte decoder with rotary positions, RMS normalization and AdamW. Weights and optimizer state are checkpointed every interval.

```sh
python3 -m pip install '.[train]'
python3 scripts/prepare.py text
python3 -m arx inspect examples/nanochat/plan.json
python3 -m arx run examples/nanochat/plan.json --out runs/bytes --freeze-only
python3 -m arx resume runs/bytes
python3 -m arx replay runs/bytes --trace r000-arx
```

## A short training win that disappeared

[![Loss gain over 144 updates and ten final pairs, with negative transfer](media/rtl.png)](docs/trace-rtl.md)

On the generated [trace-to-RTL task](docs/trace-rtl.md), 55 of 80 fresh comparisons against the baseline reversed direction between steps 24 and 144. Both nominations with a positive mean gain on the original test lost on the shift. All eight campaigns retained the baseline.

## Does earlier evidence help?

Use `--policies fixed memory schedule arx` for a two-by-two comparison of prior trajectories and adaptive scheduling. `--policies all` also runs a greedy keep-or-discard control, a tuned categorical Parzen search and OpenEvolve archive selection. The pinned byte study uses a common local Qwen3 ranker. See [how to reproduce the panels](docs/reproduction.md) and [how costs are counted](docs/costs.md).

In 768 **simulated** one-move interventions, memory changed 446 moves. It improved the deployed result 26 times and made it worse 30 times. In 42 packing campaigns only the scheduler without memory promoted an edit. These results argue for measuring the value of recall on each task.

```sh
./reproduce check --study dispatch --tables
./reproduce bridges
./reproduce suite --plan-only
```

A [fresh-search regression](docs/repeatability.md) exposed changing archive parents even with fixed seeds. The corrected adapter reproduced all 464 jobs across two full launches. Earlier measured results remain available under their original revisions.

The greedy control applies the keep-or-discard rule from [Andrej Karpathy's autoresearch](https://github.com/karpathy/autoresearch) to the shared task. [The unmodified upstream launcher](evidence/karpathy.json) could not start the locked CUDA environment on this Mac. The matched results cannot establish superiority over the full upstream systems.

[MIT license](LICENSE) · [Attribution and pinned inputs](THIRD_PARTY.md) · [Test suite](tests/)
