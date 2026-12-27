# Release files

**[Version 0.3.0](v0.3.0/)** adds the rejection audit, parallel execution,
calculator, complete training records, report, video and offline package.

**[Version 0.2.0](v0.2.0/)** includes the offline replay, wheel, report,
source, video, captions and checksums for the search and confirmation study.

## AutoResearch-X 0.1.0 files

Download individual items below or take them from the source checkout. The release uses Git for distribution. The [checksum file](SHA256SUMS) covers twelve files including the six optional model archives.

| File | Use |
| --- | --- |
| [Offline dashboard](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/release/dashboard.html) | Save the file and open it locally. It contains 7,998 job receipts across 242 campaigns. |
| [Command and Python API](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/release/autoresearch_x-0.1.0-py3-none-any.whl) | Install in a Python 3.12+ environment. See [offline installation](../docs/reproduction.md#installing-the-command-offline). |
| [Video](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/media/demo.mp4) and [captions](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/media/demo.vtt) | See a confirmed scheduling edit and a rejected simulation result in 92 seconds. |
| [Technical report](../output/pdf/confirmation.pdf) and [bundled LaTeX](https://github.com/nazeeh111/AutoResearch-X/raw/refs/tags/v0.1.0/output/pdf/confirmation-source.tar.gz) | Compile `main.tex` from the five source files. See [the build checks](../paper/). |

## Pick a study

Use a full-history checkout of the source release. The single-branch flag keeps experimental weights out of this initial download.

```sh
git clone --single-branch --branch v0.1.0 https://github.com/nazeeh111/AutoResearch-X.git
cd AutoResearch-X
./reproduce checkpoints bytes
./reproduce assets runs/assets/bytes-checkpoints.zip
```

The first reproduction command requests the selected directories from the [model snapshot](https://github.com/nazeeh111/AutoResearch-X/tree/checkpoints-v0.1.0). It checks the [pinned Git commit](https://github.com/nazeeh111/AutoResearch-X/commit/6c35ac1306d1e4dc0629d04bf818afeb0e9ac438), requires the SHA-256 of each tensor file to match its name, reconstructs the original ZIP and verifies its digest before saving it. It does not load a model or execute code from the snapshot. The second command checks the saved download independently of the Git transport.

| Name | Experiment | Scored jobs | Distinct models within panel | ZIP size |
| --- | --- | ---: | ---: | ---: |
| `bytes` | Primary decoder | 795 | 448 | 364.0 MiB |
| `followup` | Independent pilot bank | 78 | 48 | 39.0 MiB |
| `readout` | Final nomination only | 109 | 109 | 88.6 MiB |
| `outage` | Separate recovery study | 80 | 80 | 65.0 MiB |
| `novel` | Larger model on a new book | 40 | 40 | 71.5 MiB |
| `rtl` | Generated truth tables | 160 | 100 | 81.2 MiB |

You can list several study names at once. Models shared across studies are counted in each row. The six studies use 688 different model states. A completed model can come from a rejected candidate or from a campaign without all its required pairs. Only an eligible promotion has a deployment patch. See [what the tests measure](../docs/checkpoints.md) before using a model.

## Collect everything

```sh
./reproduce checkpoints --all
./reproduce assets --all runs/assets
```

The output is about 716 MiB. Allow additional space for Git and the temporary model files. Use `--out DIRECTORY` to choose another destination. Existing verified archives are reused. A differing file causes the command to stop before replacing it. An interrupted transfer may need to download the unfinished study again. For offline use, supply `--from DIRECTORY` with an existing model snapshot containing the study folders. No external proposal weights or raw text are distributed.
