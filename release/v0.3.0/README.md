# AutoResearch-X 0.3.0

[Try the interactive replay](https://nazeeh111.github.io/AutoResearch-X/rescue.html) ·
[Run your own audit](../../docs/rescue.md) ·
[Study records](../../study/results/rescue/) · [Checksums](SHA256SUMS)

## Get the files

The source checkout includes the examples, studies and reproduction scripts.
The wheel installs a dependency-free core with the CLI, Python API, dashboard
and scheduler. Optional training dependencies are listed in the project
metadata.

| File | Use |
| --- | --- |
| [Python wheel](autoresearch_x-0.3.0-py3-none-any.whl) | Install on macOS or Linux with Python 3.12+. |
| [Offline experiment](../../demo/rescue.html) | Save and open in a browser. The 136 searches, calculator and controls work offline. |
| [Report](../../output/pdf/rescue.pdf) and [LaTeX archive](../../output/pdf/rescue-source.tar.gz) | Compile `main.tex` from the extracted archive. The [source](../../manuscript/rescue/) includes a table generator. |
| [Video](../../media/rescue.mp4) and [captions](../../media/rescue.vtt) | Follow a late winner, an early leader and a programming example in 57 seconds. |

```sh
./reproduce assets --rescue
python3 -m pip install --no-index --no-deps release/v0.3.0/autoresearch_x-0.3.0-py3-none-any.whl
arx rescue --help
./reproduce rescue
```

Check individual downloads against the manifest in a trusted source checkout
by appending their paths to `./reproduce assets --rescue`. For a directory
containing the six files and the manifest, use the `--all DIRECTORY` option.

## What changed

* `arx rescue plan` quotes a budget from an autoresearch validation log
  or a ranked list. A live audit can freeze an evaluator specification,
  issue one paired ticket at a time, resume, and report a bound on how
  many winners may remain.
* `SequentialAudit` can certify even one hidden winner at a lower
  worst-case reserve than a fixed sample of whole tests. The bound requires
  equally priced necessary checks, fixed outcomes and one independent draw.
  With [`--uniform`](../../docs/rescue.md#when-the-ranking-is-unreliable)
  or `UniformAudit` no rank receives priority.
  `run_funded` preserves the exact purchases under concurrent evaluation.
  For a single verified edit, [`--stop-on-first` or `find_one`](../../docs/rescue.md#stop-at-one-verified-winner)
  ends serial testing after every check of the first winner passes.
* [Two training studies](../../study/results/rescue/README.md) count the
  gains and failures of promoting rejected recipes. Historical priority
  helped the first sample against uniform sampling. The advantage largely
  disappeared with refunds. A second study found no reliable improvement
  in time to first success.
* [Two example patches](../../study/results/rescue/packing/) are available
  for a generated packing problem. The earlier [decoder artifacts](../../study/results/decoders/)
  include selected example weights. PMLB data, model states fitted on
  those rows and private campaign folders stay outside this release.

See the [worker comparison](../../study/dispatch.md), [trust boundary](../../SECURITY.md)
and [input provenance](../../THIRD_PARTY.md). The earlier
[search and confirmation study](../v0.2.0/) and
[seven-policy comparison](../README.md) remain available.

## What a clean replay cost

We repeated the two censuses from [a clean checkout](https://github.com/nazeeh111/AutoResearch-X/commit/3ff737263a76707a048994b68a371ec216aa5c04)
using four pinned input caches. All 32,400 long fits matched the original
state hashes and scores. One interruption left 43 completed groups and
one outstanding charge in the second census. We verified the 43 saved
groups before resuming, kept them intact and billed the interrupted
attempt at the full 28,800 units. We then applied the [accounting fix](https://github.com/nazeeh111/AutoResearch-X/commit/873cdcc946b2b75e093a649e7e261b7e56a043e2)
and repeated the worker study. Training and scoring code stayed unchanged.

| Verification work | Training units charged | Wall seconds | CPU seconds | Child CPU seconds | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 17 tables, 96 units | 2,065,024 | 5,099.4 | 128.25 | 2.34 | 113.3 |
| 10 tables, 192 units, including interrupted attempt | 2,349,440 | 6,343.3 | 147.48 | 1.33 | 129.8 |
| 27 pilot groups, three schedules | 421,920 | 813.9 | 37.21 | 5.14 | 81.8 |
| 189 other groups, four schedules | 3,957,696 | 5,318.2 | 301.80 | 13.78 | 99.6 |

The **8,794,080 training units** cover this verification only. There were no paid
model calls. Census clocks sum completed screening and assessment groups,
excluding setup, fitting the ranker and the interrupted attempt. Full
elapsed time across the restart is unknown. Worker clocks cover acquisition
including setup and shared references. Memory is the largest recorded
process high-water mark. Analysis, packaging and software tests are
outside these clocks. See the [original study ledger](../../study/results/rescue/commands.csv)
for the separate research costs.

In the 189 groups, each schedule bought the same 6,542 candidate checks and
confirmed the same 509 recipes across 82 successful groups. Immediate FIFO
finished sooner than batched FIFO on 25 of 27 tables. Its median time ratio
was **0.802** [0.727, 0.838], compared with 0.848 in the first measurement.
The median CPU ratio was 1.010 [0.999, 1.017]. These paired 95% intervals use
20,000 table resamples. Both measurements used the same shared host, data
and draws. They measure turnaround and add no independent evidence about quality.

[Download the 27 table totals](verification.csv) or [check the calculation](../../tests/test_worker_receipts.py).
Counts and training units are per schedule. Each clock sums seven groups
in nanoseconds, excluding shared setup and references. `fifo` and
`sync-fifo` use admission order. `priority` and `barrier` use historical
priority, with the second schedule in each pair waiting for the batch
to finish. Follow [the timing protocol](../../study/dispatch.md) to repeat it.
