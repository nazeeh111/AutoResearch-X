# AutoResearch-X

[![MIT license](assets/badge-license.png)](LICENSE)
[![Python 3.12+](assets/badge-python.png)](pyproject.toml)
[![Zero-dependency offline demo](assets/badge-offline.png)](#try-it-in-one-command)

Search a Git project for an improvement, then make it survive a longer test. Inspired by [Andrej Karpathy’s autoresearch](https://github.com/karpathy/autoresearch), AutoResearch-X reproduces a baseline, lets an agent choose edits within a declared scope, and saves part of the budget for fresh comparisons. A patch must beat the baseline on **every seed in both settings**. A failed or incomplete confirmation keeps the original.

[![Paired-seed promotion gate: reproduce the baseline, search a declared scope, freeze the nomination, then confirm every seed in both settings](docs/promotion-gate.png)](docs/protocol.md)

## Try it in one command

In a Git clone with Python 3.12+ on macOS or Linux, run

```sh
./reproduce
```

This runs an offline simulation and explains two decisions. The simulation keeps its baseline. A [scheduling change](evidence/dispatch/patches/r000-arx.patch) qualifies for a patch but misses the harder workload's target. Run it again to check the stored results. The demo needs Python and Git. No package installation, keys or accelerator are required.

## Why AutoResearch-X vs standard autoresearch loops

The left column follows the greedy keep-or-discard control documented in this repository: keep the best short parent and try a local change. That control nominates by lowest short loss. Every policy in the released study still faces the same confirmation gate. These records cannot rank complete autonomous systems.

| | Short-horizon keep or discard | AutoResearch-X |
| --- | --- | --- |
| Search | Keep the best short parent and try a local change | Choose edits inside a declared scope and save part of the budget for fresh comparisons |
| Nomination | Lowest short loss, with ties staying on the earlier recipe | Best extended result if available |
| Before testing | A short winner is only a nomination | All searches stop, then the nomination is frozen |
| Promotion | A nomination is not yet a released patch | Every seed in both settings must beat the baseline |
| Failed check | Incomplete evidence cannot promote an edit | A failed or incomplete confirmation keeps the original |
| Test scores | Development scores guide search | No test score is returned to the proposer |
| First run | A training study can need optional packages | `./reproduce` needs Python 3.12+ and Git |

[Watch the 92-second demo](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/media/demo.mp4) · [Captions](media/demo.vtt) · [Download the offline dashboard](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/release/dashboard.html) · [Report](output/pdf/confirmation.pdf) · [LaTeX](paper/) · [Downloads](release/) · [Release notes](https://github.com/nazeeh111/AutoResearch-X/releases/tag/v0.1.0)

For a small checkout, use `git clone --single-branch --branch v0.1.0 https://github.com/nazeeh111/AutoResearch-X.git`. This keeps the optional [checkpoint snapshot](release/) separate. To follow this page locally, open `release/dashboard.html` after cloning.

## Trace a training result

[![A byte decoder trained from fresh starts reduces held-out loss on all ten pairs after 192 updates](media/bytes.png)](docs/byte-model.md)

A [single recipe](evidence/bytes/patches/r000-arx.patch) explored at 32 updates was continued to 64, frozen, and tested against the baseline at 192. In five paired starts the mean loss fell from **3.5481 to 3.4316 bits per byte**. On different training text at twice the context length it fell from **3.5161 to 3.3970**. The weakest of the ten improvements was 0.0755. This campaign took 2,644.98 active seconds including its share of the pilot.

```sh
python3 -m arx explain evidence/bytes r000-arx
./reproduce evidence/bytes --trace r000-arx
python3 -m arx status evidence/bytes r000-arx --job final-00-candidate
```

Replay verifies the recorded decisions offline. A [fresh checkout](evidence/rechecks/bytes/r000-arx/readback.json) also trained all 20 jobs again, matching every score, learning curve and checkpoint hash. To repeat the measurement, follow the [training walkthrough](docs/byte-model.md). The [independent decoder](docs/independent.md) checks saved models with a separate NumPy implementation.

## What held up?

The CPU experiment ran six blocks with a common local Qwen3 ranker and seven policies. Of 42 scheduled campaigns, **30 earned patches**. Of those, 27 reached 3.5 bits per byte in both settings. Eight completed and kept the baseline. Four were incomplete.

| Search policy | Complete | Promoted | Hit target | Mean seconds to a hit |
| --- | ---: | ---: | ---: | ---: |
| Greedy keep or discard | 6/6 | 6 | 5 | 2,188 |
| Tuned categorical Parzen | 3/6 | 2 | 2 | 1,687 |
| OpenEvolve archive | 6/6 | 2 | 2 | 1,979 |
| Fixed | 6/6 | 4 | 4 | 1,864 |
| Fixed with recall | 6/6 | 6 | 6 | 2,151 |
| Adaptive schedule | 6/6 | 5 | 3 | 2,164 |
| Adaptive schedule with recall | 5/6 | 5 | 5 | 2,313 |

Time averages include only hits. [Compare every attempt](evidence/analysis/bytes.csv), [all costs and uncertainty](evidence/results.md), and [the storage failures](docs/storage.md). All completed campaigns matched on updates, scoring work, proposal model and tokens. Actual elapsed time varied on the shared CPU. A separate $1-per-hour reservation simulation charges each method the same amount. No provider billed this study.

- **The deadline changed the result.** In a [retrospective comparison](evidence/results.md#policy-changes-at-shorter-deadlines) across the two schedules, policies with prior evidence gained 0.0418 more bits per byte at 3,600 seconds (95% block interval 0.0149 to 0.0690). At 1,800 seconds they gained 0.0162 less. This compares whole policies, including their nomination rules. The independent scheduling effect was uncertain. [Changing only the last choice](docs/readout.md) helped once, harmed twice and tied twice.
- **Early rankings changed.** The order between distinct nominees reversed in 289 of 1,010 comparisons. At equal update counts, [continuing one short run](docs/horizons.md) predicted later order more accurately than averaging two starts.
- **Transfer remained uncertain.** Four of seven first-block recipes passed all five seeds on [a larger decoder and a different book](docs/transfer.md). Tuned Parzen search produced the lowest mean loss there. The recall-only recipe passed the original study and lost on one new seed.

The [unchanged upstream launcher](evidence/karpathy.json) could not run its locked CUDA environment on this Mac. The greedy rule and OpenEvolve population are component controls. These data cannot rank complete autonomous systems. Use `./reproduce history` to verify [Karpathy's published H100 log](docs/upstream.md) separately.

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
| [Compression](docs/compression.md) | Codec options | Byte-for-byte decompression of different text and chunk sizes |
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

## Inspect an edit in another domain

[![One dispatch edit improved all ten matched pairs while missing the shifted target](media/dispatch.png)](evidence/dispatch/traces/r000-arx.json)

The circled trial changed how the simulated job shop prioritizes urgent, high-value work. The shifted workload still averaged 32.40 weighted minutes late against a target of 20. [Inspect the edit](evidence/dispatch/patches/r000-arx.patch) or [check its 20 fresh scores](evidence/rechecks/dispatch/r000-arx/readback.json).

```sh
python3 -m arx recompute evidence/dispatch r000-arx \
  --evaluator examples/dispatch/evaluate.py --out runs/independent
```

## A short training win that disappeared

[![Loss gain over 144 updates and ten final pairs, with negative transfer](media/rtl.png)](docs/trace-rtl.md)

On the generated [trace-to-RTL task](docs/trace-rtl.md), 55 of 80 fresh comparisons against the baseline reversed direction between steps 24 and 144. Both nominations with a positive mean gain on the original test lost on the shift. All eight campaigns retained the baseline.

## Does earlier evidence help?

Use `--policies fixed memory schedule arx` for a two-by-two comparison of prior trajectories and adaptive scheduling. `--policies all` also runs a greedy keep-or-discard control, a tuned categorical Parzen search and OpenEvolve archive selection. The pinned byte study uses a common local Qwen3 ranker. See [how to reproduce the panels](docs/reproduction.md) and [how costs are counted](docs/costs.md).

In 768 **simulated** interventions, memory changed the next experiment 405 times and changed only which branches stopped in another 41 cases. The deployed result improved 26 times and worsened 30 times. The [decision analysis](docs/decision-study.md) separates these effects. In 42 packing campaigns only the scheduler without memory promoted an edit. These results argue for measuring the value of recall on each task.

```sh
./reproduce check --study dispatch --tables
./reproduce bridges
./reproduce suite --plan-only
```

A [fresh-search regression](docs/repeatability.md) exposed changing archive parents even with fixed seeds. The corrected adapter reproduced all 464 jobs across two full launches. Earlier measured results remain available under their original revisions.

## Reproduce or extend the work

```sh
./reproduce check --tables
./reproduce check --tables --diagnostics
```

The first command verifies the released records and numerical tables. The second adds slower diagnostics and needs the original Git history. Use [the pinned suite](docs/reproduction.md#one-command-for-the-complete-comparison) to rerun searches and confirmations. See [checkpoint checks](docs/checkpoints.md) to recompute scores without training.

[Bring a project](docs/your-project.md) · [Experiment records](evidence/README.md) · [Protocol](docs/protocol.md) · [Trust boundary](SECURITY.md) · [Report a bug](https://github.com/nazeeh111/AutoResearch-X/issues)

[MIT license](LICENSE) · [Attribution and pinned inputs](THIRD_PARTY.md) · [Test suite](tests/)
