# AutoResearch-X

**Which good experiments did you stop too early?**

AutoResearch-X searches a Git project, learns from previous runs and checks
promising edits from scratch. Give it a budget and an evaluator. It can
extend an experiment, branch, replicate, or revisit a rejection. Only an edit
that passes the frozen confirmation rule earns a patch.

[**Try a blind pick**](https://nazeeh111.github.io/AutoResearch-X/rescue.html) ·
[Plan a budget](https://nazeeh111.github.io/AutoResearch-X/rescue.html#budget) ·
[Watch in 57 seconds](https://github.com/nazeeh111/AutoResearch-X/raw/c4b87951fb2390a3e5025e0bcfcef210d824d0cd/media/rescue.mp4) ·
[Captions](media/rescue.vtt) · [Paper](output/pdf/rescue.pdf) ·
[LaTeX](manuscript/rescue/) · [Download](release/v0.3.0/)

[![Trial 5 on MUX6 moved from last to third. Open the replay to follow all 24 candidates.](media/rescue.png)](https://nazeeh111.github.io/AutoResearch-X/rescue.html)

On MUX6, the last-place trial beat its baseline by more than 1% on
**all six** longer tests. On another task the early leader fell to last.
We picked these examples after scoring. The demo lets you choose before
revealing the results across 136 searches.

## Follow a decision

```sh
git clone --depth 1 --single-branch --branch codex/reject-audit https://github.com/nazeeh111/AutoResearch-X.git
cd AutoResearch-X
./reproduce rescue
```

The replay works offline with Python 3.12+ on macOS or Linux. It follows
the frozen sample, charges each paired check and explains why the second
search kept the baseline.

| Command | What it checks |
| --- | --- |
| `./reproduce rescue --refit` | Refit the illustrated trial and its baseline, reload all 12 checkpoints and independently score them. |
| `./reproduce rescue --verify` | Rebuild the rankings, comparisons, bounds and cost tables from both studies. Check the worker schedules. |
| `./reproduce rescue --train` | Repeat both studies from pinned data, regenerate archive rankings and run the timing comparisons. |
| `./reproduce proof --trace` | Follow three earlier decisions through fresh seeds and the final verdict. Add `--train` to refit all 46 models. |

Full runs use the [pinned environment and inputs](docs/rescue.md#reproduce-the-studies).
The [records](study/results/rescue/) include unsuccessful trials and a second
clean run of each census.

## Audit an existing search

You can bring a ranked JSON list or the original five-column `results.tsv`
from [Karpathy’s autoresearch](https://github.com/karpathy/autoresearch).
This command quotes a budget locally without running any code from the log.

```sh
python3 -m arx rescue plan results.tsv --misses 1 --checks 6
```

Suppose there are **20 rejected trials** and a winner must pass six equally
priced checks. How much should you reserve for at least a 95% chance of
finding one if any exist?

| What you need to protect | Whole tests reserved up front | Sequential checks reserved |
| --- | ---: | ---: |
| Even a single winner among 20 | 114 | **73** |
| A group of at least five winners among 20 | 54 | **33** |
| Even a single winner among 102 | 582 | **345** |

Freeze the trials, required checks and seeds. Shuffle the check order for
each trial. A failed necessary check releases the remaining tests for
another trial. These are **worst-case reserves for one draw**. The bound
survives an arbitrarily bad ranking. It requires fixed potential outcomes
and a complete audit. The numbers say nothing about actual time saved.

**No trusted ranking?** [Use `--uniform`](docs/rescue.md#when-the-ranking-is-unreliable)
to give every trial the same chance to go first. For one winner among
20, the worst-case mean is 39.25 checks if you can run to success.
The 73-check reserve above limits the chance of running out early.

**Only need one patch?** [Stop on the first fully verified winner](docs/rescue.md#stop-at-one-verified-winner)
with `--stop-on-first` or `find_one` in Python. You keep the same chance
of finding a winner and give up the count estimate on success.

**Use more workers without changing the test.** In a
[four-worker comparison](study/dispatch.md), removing waits between
batches reduced median elapsed time by **15.2%** across 27 tables
(paired 95% interval 9.7% to 23.1%). All four schedules ran the same
6,542 checks and confirmed the same 509 recipes. CPU time was similar.
This measures the candidate stage on one shared host.
A [clean replay](release/v0.3.0/README.md#what-a-clean-replay-cost) matched every
purchase and reproduced the reduction in elapsed time.

[Run a resumable audit](docs/rescue.md) · [Use multiple workers](docs/rescue.md#run-in-parallel) ·
[See two working patches](study/results/rescue/packing/) · [Read the proof](output/pdf/rescue.pdf)

## How much did history help?

We measured all **5,184 proposals** from 27 classification tables,
including every reject. With baselines, that took 32,400 long
CPU fits. Every recipe faced three new starts in each of two settings.
A separate NumPy scorer checked every verdict.

| Experiment | Result |
| --- | --- |
| [17 tables, 96-unit runs](study/rescue_protocol.md) | **37.0%** of comparable pairs reversed rank. Of 1,083 recipes passing the first setting, 345 had worse mean loss than baseline on transfer. |
| [Ranked versus uniform sampling](study/results/rescue/comparisons.csv) | History recovered **+0.069** qualifying recipes per search initially, paired 95% interval [0.021, 0.127]. After both methods reused spare checks, the difference was +0.008 [−0.006, 0.024]. A simple slope rule had higher mean yield. |
| [10 further tables, 192-unit runs](study/rare.md) | Giving the first test to the historical model’s choice cost 16 more units to a first success on average, 95% interval [−50, 72]. No clear speed advantage. |
| [2,828 archived groups](study/results/rescue/archives.json) | Greedy validation had higher mean yield on LCBench. The risk-limited sample had higher mean yield on the architecture archive. Both comparisons reuse logged outcomes. |

The intervals above are for individual contrasts. The initial advantage
over uniform sampling also crosses zero after adjustment across ten
controls. In the second study, five tables supplied 721 of 726 qualifying
rejects. The only two groups with a single winner were on likely aliases
of earlier LCBench development tasks. Excluding those tables after the
fact, history first cost 47 more units on average. [Inspect the concentration, costs and uncertainty](study/results/rescue/README.md).

## Earlier experiments

[Try 100 searches](https://nazeeh111.github.io/AutoResearch-X/) ·
[Follow a backup through 13 paired wins](https://nazeeh111.github.io/AutoResearch-X/#backups) ·
[Watch the first walkthrough](media/decision.mp4) · [Paper](output/pdf/exchange.pdf)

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
| Repeat the earlier studies | [`./reproduce all` and input pins](study/README.md#replay-or-retrain) · [Clean repeat](study/repeat.md) · [Tests](tests/) |

Inspired by [Andrej Karpathy’s autoresearch](https://github.com/karpathy/autoresearch).
The new comparisons isolate decisions on shared proposals. The
[original H100 run](docs/upstream.md) is a separate reference. The
[earlier seven-policy study](https://github.com/nazeeh111/AutoResearch-X/tree/v0.1.0#readme)
covers a shared local language model, memory and scheduling ablations.
All new training here ran on CPU.

[MIT license](LICENSE) · [Attribution and inputs](THIRD_PARTY.md) · [Report a problem](https://github.com/nazeeh111/AutoResearch-X/issues)
