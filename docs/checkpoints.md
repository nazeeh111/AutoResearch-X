# Verify a saved training result

Every neural confirmation job starts from a new model and optimizer. During training the worker saves intermediate weights, both optimizer moments, optimizer step counters, curve points and accumulated timing. The parent commits each partial state before accepting a later one. On restart it validates the last effect, hashes and interval position. The final receipt identifies the tensor file by its SHA-256. The original model and proposal weights have different roles. The external proposal model is never redistributed.

## Three ways to check a result

1. **Replay** reconstructs job identities, costs, proposals conditional on recorded draws, and the decision. It needs neither model weights nor a test corpus.
2. **Rescore** loads saved parameters and reads the evaluator inputs. It can detect a disagreement between claimed and reproducible held-out scores.
3. **Recompute** starts fresh at step zero, repeats every pair and compares outcomes. Its output is a second, independent ledger. Use a new output directory to run again. Reusing a completed directory checks the original readback without spending more compute.

```sh
python3 -m arx replay evidence/rtl --trace r000-arx
python3 -m arx rescore evidence/rtl r000-arx
python3 -m arx recompute evidence/rtl r000-arx --out runs/new-rtl
python3 -m arx verify-recheck evidence/rtl r000-arx runs/new-rtl
```

Scoring and training require the train extra. For the byte decoder, first prepare the pinned text with `python3 scripts/prepare.py text`. Do not provide another book or a different tokenizer.

## Plan for retained states

For a new study, check the filesystem that will hold the controller directory. The path must already exist.

```sh
python3 -m arx inspect examples/nanochat/plan.json --policies all --repeats 6 --storage-at .
python3 -m arx status runs/bytes --follow
```

The two standard decoders use 851,624 bytes per recorded SafeTensors state in the pinned environment. With a pilot of 12 two-interval trajectories, 42 campaigns, two baseline screens, 12 search intervals and 20 six-interval confirmation jobs per campaign, the estimate is 5,652 states or 4,813,378,848 bytes. Identical states in one campaign can share storage. Model files, the corpus, temporary writes, logs and exports need additional space. In Python, `arx.storage.checkpoint_space(plan, campaigns, directory=path)` returns the same estimate.

The live terminal updates the remaining estimate from committed work and warns if free space falls below it. An in-flight job counts at its full allocation. The estimate is advisory. It reserves no space and never deletes files. Other work on a shared volume can consume available capacity, as in the [recorded interruption](storage.md).

## Release downloads

The Git tree contains the first matched original and shifted pairs for selected campaigns. The [optional archives](../release/) contain every distinct state from completed confirmation jobs, including rejected candidates for research. A file in a ZIP is not a recommendation to deploy it. Only a recorded promotion yields a standalone patch.

Each archive contains regular files named `checkpoints/<sha256>.safetensors`. No executable object loader, optimizer pickle, raw text, local paths, feature cache, model prompts or task code is needed to open the tensors. The released width-48 decoder has ten parameter tensors. Each file holds those ten, their two moments and ten counters, plus a global step. The packager checks every expected name, dimension, offset, datatype and step. It rejects a hidden payload, extra member or byte outside the tensor region.

From the release checkout, use `./reproduce checkpoints bytes --out .` to fetch the byte-model states and rebuild their archive. Replace `bytes` with a study name below for other weights. The default output is `runs/assets` when `--out` is omitted. Inventory checks require the standard library. Add `--rescore` for a fresh CPU evaluation from each set of weights.

```sh
python3 scripts/checkpoints.py bytes bytes-checkpoints.zip
python3 scripts/checkpoints.py bytes bytes-checkpoints.zip --rescore
python3 scripts/checkpoints.py rtl rtl-checkpoints.zip --rescore
python3 scripts/checkpoints.py followup followup-checkpoints.zip --rescore
python3 scripts/checkpoints.py readout readout-checkpoints.zip --rescore
python3 scripts/checkpoints.py outage outage-checkpoints.zip --rescore
```

The separate scorer uses double-precision log-softmax, target indexing and a sum of token log probabilities. It also independently generates each output bit for the lookup-table panel. Absolute loss disagreement above one part in a million fails the check. If platform kernels differ, report the discrepancy before relying on a different result.

To check the model computation itself, use the [independent NumPy decoder](independent.md). It reads the same files and reconstructs attention and rotary positions independently. Its published double-precision scores and decision checks are available [by panel](../evidence/reference/).

## Additional selection and transfer runs

The follow-up archive includes all 78 scored roles, even when another job in an arm timed out in the [new pilot block](followup.md). The readout archive covers jobs from [changing the final choice alone](readout.md). Its keys are named after the fixed search paths they reuse. Each entry is bound to the new six-choice freeze. These files are never training inputs to a later selection.

The [cross-corpus study](transfer.md) changes the architecture. Its archive uses a separate shape check for width 64, depth three, 14 parameter tensors, and 512 optimizer updates. To verify the file inventory, use

```sh
python3 scripts/novel_weights.py novel-checkpoints.zip
```

With `--rescore`, the checker also fetches the pinned book if absent, reconstructs each 8,192-target sequence and computes a double-precision mean loss from saved parameters. The full corpus is excluded from the archive.

## Trace to RTL

This task uses generated input-output traces for three-input Boolean functions. It does not require an external Trace-RTL checkpoint. After learning to emit the eight-bit lookup table, each model is tested both by teacher-forced log loss and by the truth table of the generated circuit. A lower log loss need not imply more exact circuits.

With Icarus Verilog and vvp available, verify the included Verilog designs and every possible input. Use an empty output directory without `--verify` to generate the sources again from the released matched pairs.

```sh
python3 scripts/rtl_check.py evidence/rtl evidence/hdl --verify
python3 scripts/rtl_check.py evidence/rtl runs/generated-hdl
```

## Incomplete work

An expired job can leave a verified checkpoint and a partial learning curve. The [partial-work directory](../evidence/partial-work/) is deliberately separate from the final states in the release archives. The diagnostic requires a failed terminal receipt, checks its hash, resource timings, update count, shapes and file digest, and records the additional training and development tokens. To verify the last development score, use the pinned trainer environment and prepared text.

```sh
python3 scripts/partials.py followup --rescore-dev work/data
```

The command never evaluates the missing final score. The deadline and verdict remain unchanged.
