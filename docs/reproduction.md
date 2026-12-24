# Reproduction and provenance

## Offline replay

Use a Git clone with Python 3.12 or newer on macOS or Linux. The default path requires the standard library and Git. It does not fetch dependencies.

```sh
./reproduce
./reproduce evidence/dispatch --trace r000-arx
python3 -m arx advise evidence/dispatch
python3 -m arx analyze evidence/dispatch
```

The first command replays three real decisions offline, including a recovered
backup that won all thirteen comparisons. Add `./reproduce proof --trace`
to see the seeds, checkpoint digests and longer measurements. Use
`./reproduce proof --trace --train` to refit the 46 jobs. This needs
the pinned training tools and public data described in the
[study guide](../study/README.md). Run `./reproduce all` to rebuild
the new panels and verify them against the release. To recheck a
finished run without training, use [`./reproduce compare`](../study/repeat.md).
The [evidence index](../study/results/README.md)
distinguishes historical endpoints, independent fits and timing costs.

## Earlier campaigns

Run `./reproduce demo` to simulate a crossing curve and explain the
recorded dispatch case. The other commands above inspect that study.
The trace includes the original Git commit, frozen choice, patch, seeds,
reset step, longer horizon, score and any weight digest. Replay verifies
the source version, chained logs, development decisions, reserve,
pair assignments and promotion rule. It treats OpenEvolve parent draws
and local language-model logits as observations. It regenerates proposals
and rankings conditional on those draws.

The recorded shop decision can also be checked from scratch with no third-party packages.

```sh
python3 -m arx recompute evidence/dispatch r000-arx --evaluator examples/dispatch/evaluate.py --out runs/shop-proof
python3 -m arx patch evidence/dispatch r000-arx --repo . --out runs/shop.patch
git apply --check runs/shop.patch
python3 -m arx verify-recheck evidence/dispatch r000-arx runs/shop-proof
```

The positive decision is deliberately separate from attaining the absolute target. Every paired improvement clears the minimum gain. The harder stream still exceeds the time-late target.

## View several campaigns offline

```sh
python3 -m arx export evidence/dispatch evidence/repair --out runs/studies.html
```

The single HTML file includes the verified observations. After selecting a trial, bookmark the file URL to return to it. In a multi-study export the fragment identifies the study by its full freeze digest, so a different ordering of the same panels preserves the selection. Browsers that restrict local history changes may leave the address unchanged. Change the **Study** selector, then open the comparison tab or select a method and block. Select a score to trace its hypothesis, exact diff, trial cost and seed. **Save patch** is available only on a verified promotion's nominated edit. It writes the original unified diff and never applies it. The summary and hash view works without model libraries. For an active study use `arx serve` or `arx watch` on one directory.

### Inspect a running study without a browser

```sh
python3 -m arx status runs/bytes --follow
python3 -m arx status runs/bytes r000-arx --follow --interval 10
python3 -m arx status evidence/dispatch r000-arx --job final-00-candidate
```

The first view counts committed jobs, including any that failed, against the nominal allocation. It does not estimate how much of an unfinished job was executed. The second follows one arm. The third links an individual confirmation to the frozen development hypothesis and the exact diff. A baseline job never borrows the candidate's edit. Search and frozen views are provisional. Only a completed study that passes replay is marked verified. Press Ctrl-C to leave a live view without stopping training. Redirecting output to a file produces one plain-text entry per change.

## Launch the pinned panels

`./reproduce fresh NAME` runs the specified panel in a clean local clone of the recorded revision. Use a full Git clone and [uv](https://docs.astral.sh/uv/) for the CPython 3.12.13 environment. The command can fetch public code, datasets and dependencies. Use `--current-python` with a prepared environment to skip environment provisioning. Use `--prepare-only` to resolve inputs before computing, `--freeze-only` to stop at the cohort seal, or `--out DIRECTORY` to choose a new study. Repeating the original command checks the pinned state before any further work. A shallow history can require an upstream Git fetch. No paid service is used.

| Name | Blocks | Proposal source | Output |
| --- | ---: | --- | --- |
| `dispatch` | 3 | Local Python agent | Literal changes to a Python scheduling rule |
| `repair` | 2 | Common seeded actor | Accuracy of Repair Loop's lookup engine on generated requests |
| `routing` | 3 | Common seeded actor | Valid closed tours on generated points |
| `packing` | 6 | Common seeded actor | Online packing rule with a separate pilot study |
| `compression` | 3 | Common seeded actor | Lossless zlib size on fixed text |
| `simulator` | 12 | Common seeded actor | Explicitly simulated learning curves |
| `rtl` | 2 | Common seeded actor | Trained trace-to-lookup-table decoder |
| `bytes` | 6 | Local Qwen3-0.6B Q4_K_M | Trained byte decoder |

The dispatch panel uses a custom direct proposer and one adaptive policy. The RTL panel compares four policies. All other panels compare seven. The first byte panel uses commit `767fe60d1e0c8d61f4ae3dd8ea2000b0b8d1750c`. The additional packing panel uses `0cfbd9a2cff92a4b1152fc7417ca2d871c855272`. The other panels use `c631955a85c5a366529c1d77f744c8074bf94fd4`. Exact source records and the SHA-256 of the text are checked. Calibration, search and confirmation each use deterministic seeds. Timing, floating-point reductions, letter logits and unordered archive draws may vary by host. Use recorded replay for exact historic decisions.

The historical population selector could produce different parents from the same prefix. [A fresh-start investigation](repeatability.md) includes the divergent run and two complete tests of the correction. The default fresh launcher uses the original controller. Supply `--current-controller` for a new study with the released controller and the pinned task inputs.

For the byte panel, the bootstrap needs curl, CMake and a C++17 compiler. It downloads a 523 MB [verified Qwen model blob](https://ollama.com/library/qwen3%3A0.6b-q4_K_M/blobs/7f4030143c1c) and builds the CPU ranker from pinned llama.cpp sources when absent. Existing reviewed binaries and weights can be specified by `ARX_RANKER` and `ARX_GGUF`. The byte panel is substantial. Inspect the limits first. The Python requirement pins describe the measured macOS environment. A Linux PyTorch installation may require additional platform packages.

```sh
python3 -m arx inspect examples/nanochat/plan.json --policies all --repeats 6
./reproduce fresh bytes --prepare-only
./reproduce fresh bytes
```

## Additional checks

| Question | Check |
| --- | --- |
| Do all recorded decisions agree with the raw pairs? | `./reproduce check --tables` checks the public inventory, traces, receipts and tables offline. Add `--diagnostics` for the slower simulator and archive checks from a full Git clone. |
| Can an independent model reproduce the losses? | [Reimplement the forward calculation](independent.md) from the checkpoint archives. |
| Does resuming a short run beat repeating it? | [Compare rankings](horizons.md) at the same update count. |
| Which decision changed? | [Toggle one move](decision-study.md) in a simulation or [change only the final selection](readout.md) in the byte study. |
| Does an edit travel? | [Change the corpus, model and horizon](transfer.md) together. |
| Can the patch be used? | [Apply a packing rule](packing.md) and compare its output against a separate interpreter. |
| Can another tool check the decision? | `./reproduce bridges` runs X Factor and Repair Loop on the dispatch promotion. |
| How are costs compared? | [Simulate a common reservation](costs.md) with observed completion times. |

See the [project guide](your-project.md) for setup, [protocol](protocol.md) for the decision rule and [adapters](adapters.md) for local and remote workers.

### What identifies the measured ranker?

The [original registration](https://github.com/nazeeh111/AutoResearch-X/blob/f03b17eaa82bf49b82846daf1ee8ab3dca650ee6/evidence/followup-plan.json) and both measured byte panels identify the executable by SHA-256 `482de239a405655c0734ea28b151d739908835770708e8f8c3e8e32f14f4df1f`. We hashed the retained binary separately and checked the result against those records. The release verifier uses the same fixed expected digest. The [source](../integrations/rank.cpp) and [build command](../scripts/build-ranker.sh) are public. The binary is excluded. A fresh build can differ across toolchains. This check verifies identity against a published commitment. It cannot prove which process actually ran.

## Upstream eligibility

Use `./reproduce history` to reconcile the [published upstream H100 history](upstream.md) with its retained training commits. The results of that archival check are excluded from the measured CPU panels.

`python3 scripts/upstream.py --out runs/eligibility.json` verifies the exact pinned upstream files and reports hardware availability. On macOS the offline test also tries the frozen CUDA environment. [The recorded check](../evidence/karpathy.json) failed before training. It contributes no quality observation. To run the unmodified baseline on compatible NVIDIA hardware, first follow [upstream data preparation](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117) on that machine. Use the launcher with `--run` and a new output path for one bounded measurement. The upstream environment, kernels, training data and a separate agent session for its open-ended loop are outside the CPU panel.

## One command for the complete comparison

```sh
./reproduce suite
```

Use this for a fresh, substantial computation. It selects all eight pinned panels and writes private state to `runs/suite`. The common wrapper seals every selected study before allowing any confirmation, including when two panels use the same held-out text. It reconstructs prior registrations on resume. It generates each panel's analysis and CSV and returns a nonzero status if evidence is incomplete. A changed panel list requires a new directory. Because the wrapper uses a stricter barrier across tasks, elapsed times and ordering of work across tasks can differ from the original collection.

- `./reproduce suite --plan-only` lists all 235 scheduled campaigns and their ceilings without starting training.
- `./reproduce suite dispatch repair --out runs/two --freeze-only` searches two tasks and exits before scoring. Repeat without `--freeze-only` to confirm both.
- `./reproduce suite --current-python` uses an already prepared environment. With the default setup, Git, uv, curl, CMake and a C++17 compiler are needed.
- `./reproduce suite bytes compression --with-followup --byte-workers 3 --out runs/text` reproduces the shared text design. All 70 campaigns search before any of the three panels confirms. The last seven campaigns are a separate sensitivity study with their own calibration costs. The output contains independent tables for each panel. Add `--freeze-only` to inspect every nomination before proceeding. Keep the other flags identical on resume. This command does not simulate the original service interruption.
- Standalone analyses of [individual interventions](decision-study.md), [second-corpus transfer](transfer.md), [ranking forecasts](horizons.md) and the [unchanged upstream eligibility check](../scripts/upstream.py) have separate inputs and costs. They are outside the eight-panel launcher.

Use `python3 scripts/figure.py evidence/dispatch r000-arx --out runs/dispatch.png` to draw a static decision chart with Pillow. A ring identifies the nomination in a short-score plot. For a neural model the left panel shows the mean development gain by update, with held-out effects in the right panel.

## Concurrent confirmation on one CPU host

The measured primary search and each secondary panel used a single stream. The primary confirmation used three independent worker processes on the same host. Workers own blocks 1 and 4, 2 and 5, and 3 and 6, respectively. Block numbers here begin at one. Within a block, the order of methods and seed pairs follows the study header. Individual wall times can overlap. Each trainer has one thread. The parent holds an exclusive study lock, passes the lock to the workers and independently checks every log before writing the decisions.

For an individual frozen panel, with the pinned Python environment active, run

```sh
./reproduce fresh bytes --freeze-only
./reproduce confirm runs/bytes --workers 3 --preflight
./reproduce confirm runs/bytes --workers 3
```

The preflight reads the search prefix and any in-progress confirmation receipts. It never evaluates a candidate. Use the last command again to resume an interrupted run. Changing the worker count or scheduler after confirmation begins is rejected. Use the suite command above when testing multiple studies against the same text.

Concurrent confirmation supports unbilled, local CPU studies with built-in evaluators. The usual sequential command works on other configurations. Historical studies use the exact original trainer and controller. Portable exports are for inspection and independent retraining. Resume needs the private working directory.

## Verify release downloads

For [0.2.0](../release/v0.2.0/), check the seven files in a trusted
checkout with `./reproduce assets --exchange`. Append downloaded file
paths for an additional comparison against that checkout. The historical
downloads have their own inventory.

### Version 0.1.0

Use a trusted checkout of the [v0.1.0 source](https://github.com/nazeeh111/AutoResearch-X/tree/v0.1.0). Choose the items you need from [the download guide](../release/). The wheel, dashboard, report, source and video are already in the checkout. The larger models live in a separate data snapshot. From the checkout, pass the downloaded paths to the offline checker before opening or installing them.

~~~sh
./reproduce assets release/dashboard.html media/demo.mp4
./reproduce checkpoints bytes
./reproduce assets runs/assets/bytes-checkpoints.zip
~~~

To check the entire set including the downloaded checksum file, use `./reproduce assets --all DIRECTORY`. The [manifest](../release/SHA256SUMS) in Git binds the wheel, dashboard, video, captions, paper, source and six model archives. The checker also compares the archive digests with the experiment inventories and checks the report and video against the copies in Git. Use a checkout you trust independently. A checksum by itself cannot authenticate the publisher.

## Installing the command offline

A built wheel includes the CLI, Python API and dashboard assets. Use the matching release files after verifying their SHA-256 digests. In a virtual environment, install the dependency-free core without a package index.

```sh
./reproduce assets --exchange
python3 -m pip install --no-index --no-deps release/v0.2.0/autoresearch_x-0.2.0-py3-none-any.whl
arx --help
arx status evidence/dispatch r000-arx --job final-00-candidate
```

Use the source checkout for the recorded studies and the reproduction scripts. The wheel carries no private runs, corpus, model weights or account files. The optional training libraries have their own [pinned environment](../requirements-macos.txt).

To rebuild the release wheel from a Git checkout, use Python 3.12.13 with [these packaging versions](../requirements-build.txt). The packer fixes the ZIP timestamp and checks every member against a file allowlist and the source bytes. A repeat build on the release host must be byte-identical. Compression library versions can vary across platforms.

```sh
python3 scripts/package.py dist/local
```

### Check a dashboard export

Use the same checkout that generated the snapshot. The verifier reads the JSON data without executing embedded scripts and checks that the dashboard assets match the checkout. With Node.js installed, run

```sh
node scripts/check_dashboard.cjs runs/studies.html --each
```

This exercises the view calculations for every recorded trial, checks the approved patch links against their original bytes, and reopens the nominee bookmarks after reversing the order of the studies. It can detect missing fields in a failed trial. It does not test the host browser's layout or network permissions.
