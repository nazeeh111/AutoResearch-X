# AutoResearch-X 0.2.0

[Replay a decision](https://nazeeh111.github.io/AutoResearch-X/) ·
[Explore proxy errors](https://nazeeh111.github.io/AutoResearch-X/#proxy) ·
[Evidence index](../../study/results/README.md) · [Checksums](SHA256SUMS)

## Download

The Git tag contains the files below. The wheel includes the local CLI,
Python API, learned prior and dashboard assets. Keep the source checkout
for the examples, recorded studies and reproduction scripts.

| File | Use |
| --- | --- |
| [Python wheel](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/release/v0.2.0/autoresearch_x-0.2.0-py3-none-any.whl) | Install the core offline with Python 3.12 or later. |
| [Interactive replay](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/demo/index.html) and [campaign snapshot](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/demo/campaign.html) | Save both HTML files to the same folder and open `index.html`. |
| [Walkthrough](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/media/decision.mp4) and [captions](../../media/decision.vtt) | Watch a reversal and a backup's independent replication in 95 seconds. |
| [Technical report](../../output/pdf/exchange.pdf) and [LaTeX source](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.2.0/output/pdf/exchange-source.tar.gz) | Build `main.tex` using the [article instructions](../../manuscript/). |

## Start from a trusted checkout

```sh
git clone --single-branch --branch v0.2.0 https://github.com/nazeeh111/AutoResearch-X.git
cd AutoResearch-X
./reproduce assets --exchange
./reproduce
```

The first command after cloning verifies all seven files against
the manifest. For a separate download, append the local file paths
or use `--all DIRECTORY` with all seven files and `SHA256SUMS`. These
checks require a trusted manifest. No network access is needed for
either replay command.

In a Python 3.12+ virtual environment on macOS or Linux, run

```sh
python3 -m pip install --no-index --no-deps release/v0.2.0/autoresearch_x-0.2.0-py3-none-any.whl
arx replay study/results/packing --trace 0
arx patch study/results/packing 0 --repo . --out runs/packing.patch
git apply --check runs/packing.patch
```

Training, statistical analysis and upstream population selection use
separately pinned dependencies. See [full reproduction](../../study/README.md)
and [running a bounded search](../../docs/exchange.md). To rebuild the
wheel, use the [packaging environment](../../requirements-build.txt)
and run `python3 scripts/package.py dist/local`. The packer checks the
tracked package inventory, writes fixed timestamps and refuses to replace
an existing wheel.

## Rebuild and compare

Both [clean rebuilds](reproduction.json) matched all 22 groups of records,
including the 61 comparisons in the final panel. Each started from GitHub
without a work directory. Both used the same arm64 Mac, pinned libraries
and seeds. They overlap in time and add no independent observations to
the study.

| Checkout | Full command (s) | Separate comparison (s) | Metered phase CPU (s) | Peak reported MiB |
| --- | ---: | ---: | ---: | ---: |
| [Before automatic comparison](https://github.com/nazeeh111/AutoResearch-X/commit/ef306a87118b01e1195c8441f5eba4e7eff3ad10) | 7,217.28 | 282.12 | 1,589.94 | 528.6 |
| [With automatic comparison](https://github.com/nazeeh111/AutoResearch-X/commit/63fdea5b9c2f41e2b5579061358f5ffb6ab829ce) | 7,293.61 | Included | 1,485.71 | 694.2 |

The first checkout ran the study before the combined checker shipped.
We checked its completed directory with the second version.
Each rebuild paid for 1,539,686 classifier units, 2,851,772 regression
units, 19,976 decoder units and 2,569,056 proxy-study units. Work units
have different meanings across panels.

Command duration includes input preparation and verification. Phase
CPU sums the training and analysis meters, including child processes
where measured. It excludes some setup and checking. The raw operating
system user and system counters can omit subprocesses. Peak memory is
the largest individual reading. Do not sum overlapping timers, worker
breakdowns or memory peaks. The receipt also lists separately timed
checks and two failed cache operations during installation testing.
The documented offline pip install succeeded.

To check a finished run, use `./reproduce compare --out runs/comparison.json`.
Compare the `matches` field with the [release receipt](reproduction.json).
Thirteen timing-dependent files differed between the original
measurements and both rebuilds. The matching digests cover the
scientific content. [See what they verify](../../study/repeat.md).

## Scope

Use the [patches and example checkpoints](../../study/results/decoders/)
with the matching evaluator and original settings. The decoder task
uses a small CPU transformer. The circuit demonstration covers generated
three-input lookup tables. The earlier [agent comparison](../../evidence/results.md)
and [larger checkpoint snapshot](../README.md) remain available under
their own version. No raw input corpora, external model weights or private
run directories are part of this release.
