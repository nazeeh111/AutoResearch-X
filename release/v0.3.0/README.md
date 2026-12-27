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
