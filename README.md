# AutoResearch-X

**How many good experiments did you stop too early?**

AutoResearch-X searches a Git project, learns from earlier runs and reserves
time to test its best edits from scratch. It can revisit a rejection. If
a finalist fails a required comparison, a backup can use the remaining
budget. Only a confirmed edit earns a patch.

[**Try the interactive experiment**](https://nazeeh111.github.io/AutoResearch-X/) ·
[Watch in 95 seconds](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/media/decision.mp4) ·
[Captions](media/decision.vtt) ·
[Paper](output/pdf/exchange.pdf) · [LaTeX](manuscript/) · [Release](release/v0.2.0/)

[![A trial on Balance Scale moves from eighth place to second. Five fresh starts confirm a 4.34% reduction in mean loss. Open the interactive replay.](media/decision.png)](https://nazeeh111.github.io/AutoResearch-X/)

Trial 36 recovered. In another search, the **same decision to train longer**
dropped a winner. Try both choices across 100 real searches, or
[follow backup T7 through 13 paired wins](https://nazeeh111.github.io/AutoResearch-X/#backups).

## Replay the evidence

```sh
git clone --single-branch --branch v0.2.0 https://github.com/nazeeh111/AutoResearch-X.git
cd AutoResearch-X
./reproduce
```

This checks three recorded decisions offline with Python 3.12+ on macOS
or Linux. Add `proof --trace` to see the longer runs, seeds and state
hashes. `./reproduce proof --trace --train` refits all 46 models in these
examples. The examples were chosen after scoring.

## What worked

A weak short run can recover. **Losing a required pair** rules out an
all-pairs win. The assessor can stop that test and spend the unused
comparisons on the next backup in the frozen list.

| Experiment | Outcome at matched training work |
| --- | --- |
| [18 new regression tasks](study/refill.md) | Reusing failed tests raised the mean replicated count from **0.246 to 0.296** across schedulers. Difference +0.051, 95% family bootstrap interval [0.010, 0.105]. Two families contributed 77% of the gain. |
| [27 held-out LCBench tasks](study/protocol.md) | Adaptive search found **2.84** qualifying archived recipes per search. Halving found 2.01. A fixed six-test tree model found 2.91. |
| [25 new classification tasks](study/census.md) | Adaptive search found **1.87** confirmed recipes versus 1.98 for halving. A census of 4,800 proposals found 41 successes all 13 policies missed. |
| [20 more tasks](https://nazeeh111.github.io/AutoResearch-X/#proxy) | **389 of 709** long-run winners failed the short proxy. A planner that could skip, probe or test directly found 1.100 per search. Mandatory screening found 0.775. The same planner without probes found 1.092. Tuned Parzen found 1.200. |
| [Byte and circuit decoders](study/decoder.md) | Four byte recipes passed all ten pairs for the adaptive policy. Every circuit policy kept its baseline. |

These studies use different success criteria. Compare methods **within a
row**. Archived endpoints, repeated fits and independent tasks answer different
questions. Adaptive timing did not establish an overall advantage. See [all methods,
costs and uncertainty](study/results/README.md) and the [closest prior work](study/related.md).

## Search a repository

Try the bundled online packing problem. It takes a stream of items, proposes
small edits to a Python rule and verifies every bin assignment. The controller
can save a patch. It never applies one.

```sh
python3 -m arx inspect examples/packing/exchange.json --exchange
python3 -m arx search examples/packing/exchange.json --repo . \
  --evaluator examples/packing/evaluate.py --out runs/packing \
  --audit --reclaim --freeze-only
python3 -m arx resume runs/packing --evaluator examples/packing/evaluate.py
python3 -m arx replay runs/packing
```

To inspect an existing promotion, run `python3 -m arx replay study/results/packing --trace 0`.
Use `python3 -m arx serve runs/packing` to watch a live run, or open the
[recorded dashboard](https://nazeeh111.github.io/AutoResearch-X/campaign.html)
to follow a hypothesis, diff, curve, cost and each paired test.

| Goal | Start here |
| --- | --- |
| Train on one CPU or GPU | [Byte decoder and trace-to-RTL walkthrough](docs/exchange.md#train-a-byte-decoder-or-synthesize-a-truth-table) · [Confirmed patches](study/results/decoders/patches/) · [Example weights](study/results/decoders/checkpoints/) |
| Bring an objective, evaluator, editable fields, hardware and budget | [Search guide](docs/exchange.md) · [Example plans](examples/) · [Trust boundary](SECURITY.md) |
| Learn from history or decide whether to buy another proxy | [Scheduler API](study/README.md#try-a-scheduler) · [Assessor examples](docs/decisions.md) |
| Connect a custom agent or remote worker | [Agent and SSH adapters](docs/adapters.md) · [X Factor and Repair Loop](docs/exchange.md#verify-a-handoff) |
| Repeat the full study | [`./reproduce all` and input pins](study/README.md#replay-or-retrain) · [Clean repeat](study/repeat.md) · [Tests](tests/) |

Inspired by [Andrej Karpathy’s autoresearch](https://github.com/karpathy/autoresearch).
The new comparisons isolate decisions on shared proposals. The
[original H100 run](docs/upstream.md) is a separate reference. The
[earlier seven-policy study](https://github.com/nazeeh111/AutoResearch-X/tree/v0.1.0#readme)
covers a shared local language model, memory and scheduling ablations.
All new training here ran on CPU.

[MIT license](LICENSE) · [Attribution and inputs](THIRD_PARTY.md) · [Report a problem](https://github.com/nazeeh111/AutoResearch-X/issues)
