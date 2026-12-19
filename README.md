# AutoResearch-X

**Would a promising edit still win after a longer run on a new setting?**

AutoResearch-X takes a Git snapshot and a measurable objective. It reproduces the baseline twice, searches within a declared budget, freezes a candidate, and then starts fresh paired runs. If the candidate misses the required gain, the baseline stays in place. Every decision has a replayable record.

## Try it offline

From this checkout on macOS or Linux with Python 3.12+ and Git, run

```sh
./reproduce
```

This runs an explicit simulation of crossing learning curves. It uses the standard library and writes a private study under `runs/`. Run the same command again to verify and reuse the record. To measure a real routing heuristic with a new cohort of generated stops, use

```sh
python3 -m arx run examples/routing/plan.json --out runs/routes
python3 -m arx replay runs/routes --trace r000-arx
python3 -m arx recompute runs/routes r000-arx --out runs/independent
```

Each [plan](examples/nanochat/plan.json) specifies the objective, trusted evaluator, eligible edits, hardware, search and confirmation allocations, time limit and prices. Point `--repo` at a local Git checkout. The controller reads one tracked JSON file or the selected literals in a Python file by Git object ID. It never checks out a proposed branch into your working tree.

[Bring your own project](docs/your-project.md) · [Search over algorithms](docs/packing.md) · [Compare at equal spend](docs/costs.md)

## Train a small byte decoder

Use an isolated Python 3.12 environment. The text preparation step retrieves [Tiny Shakespeare](https://github.com/karpathy/char-rnn) at a fixed commit and checks the bytes before partitioning. The model uses rotary positions, RMS normalization, causal attention and AdamW.

```sh
python3 -m pip install '.[train]'
python3 scripts/prepare.py text
python3 -m arx run examples/nanochat/plan.json --out runs/bytes --freeze-only
python3 -m arx resume runs/bytes
python3 -m arx replay runs/bytes --trace r000-arx
```

Change the operator plan's device to `cuda` for one CUDA GPU or `mps` for Metal. Unavailable devices fail explicitly. The [trace-to-RTL task](examples/rtl/plan.json) trains the same architecture on generated truth tables, then checks every input of the generated circuit. It has no dependency on a proprietary model.

## Compare decisions

```sh
python3 -m pip install '.[compare]'
python3 scripts/prepare.py archive
python3 -m arx run examples/compression/plan.json --out runs/deflate \
  --policies all --population work/population --repeats 3
```

Prepare text first for compression. Use `--policies fixed memory schedule arx` to isolate the effects of using past trajectories and adaptively allocating trials. Choices also include a greedy keep/discard control, a tuned categorical Parzen search and OpenEvolve population selection. The default seeded proposer runs without a model. Supply a trusted local ranker with `--agent`. An SSH worker accepts the same protocol with `--ssh HOST` and a matching preinstalled `arx` on that host.

The greedy control implements the policy in [Andrej Karpathy's autoresearch](https://github.com/karpathy/autoresearch) on these tasks. A run of his unchanged NVIDIA training code is a separate experiment. See [attribution](THIRD_PARTY.md) and [trust boundaries](SECURITY.md). No speed or superiority claim follows from the examples.

## Python API

```python
import json
from pathlib import Path
from arx import run, replay, trace

plan = json.loads(Path("examples/routing/plan.json").read_text())
run(plan, repository=".", out="runs/routes")
print(replay("runs/routes"))
print(trace("runs/routes", "r000-arx"))
```

The test suite runs with `python3 -m pytest` after installing the dev extra. Training tests require the train extra. [MIT license](LICENSE)

## Watch and verify

```sh
python3 -m arx serve runs/routes
python3 -m arx export runs/routes --out runs/routes.html
python3 -m arx analyze runs/routes
```

Open [the local dashboard](http://127.0.0.1:8739/) while a study is running. If the host cannot listen on a socket, use `python3 -m arx watch runs/routes --out runs/view` and open the resulting `index.html` alongside `updates.js`. The file feed updates only from committed receipts. An exported HTML file is self-contained.

[Protocol and study design](docs/protocol.md) · [Python source edits, custom agents, prior runs and SSH](docs/adapters.md) · [X Factor and Repair Loop](docs/adapters.md#x-factor-and-repair-loop)

## Inspect the evidence

Read the [experiment records](evidence/README.md) and [pinned reproduction guide](docs/reproduction.md). A compact example traces a confirmed Python edit from four simulated batches to 24 on each of two settings, with five paired seeds per setting.

```sh
python3 -m arx explain evidence/dispatch r000-arx
./reproduce evidence/dispatch --trace r000-arx
```
