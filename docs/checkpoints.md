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

## Release downloads

The Git tree contains the first matched original and shifted pairs for selected campaigns. Optional ZIP archives on the release page contain every distinct final state of the completed campaigns, including rejected candidates for research. A file in a ZIP is not a recommendation to deploy it. Only a recorded promotion yields a standalone patch.

Each archive contains regular files named `checkpoints/<sha256>.safetensors`. No executable object loader, optimizer pickle, raw text, local paths, feature cache, model prompts or task code is needed to open the tensors. The released width-48 decoder has ten parameter tensors. Each file holds those ten, their two moments and ten counters, plus a global step. The packager checks every expected name, dimension, offset, datatype and step. It rejects a hidden payload, extra member or byte outside the tensor region.

From the release checkout, download an archive to the current directory. Inventory checks require the standard library. Add `--rescore` for a fresh CPU evaluation from each set of weights.

```sh
python3 scripts/checkpoints.py bytes bytes-checkpoints.zip
python3 scripts/checkpoints.py bytes bytes-checkpoints.zip --rescore
python3 scripts/checkpoints.py rtl rtl-checkpoints.zip --rescore
```

The separate scorer uses double-precision log-softmax, target indexing and a sum of token log probabilities. It also independently generates each output bit for the lookup-table panel. Absolute loss disagreement above one part in a million fails the check. If platform kernels differ, report the discrepancy before relying on a different result.

## Trace to RTL

This task uses generated input-output traces for three-input Boolean functions. It does not require an external Trace-RTL checkpoint. After learning to emit the eight-bit lookup table, each model is tested both by teacher-forced log loss and by the truth table of the generated circuit. A lower log loss need not imply more exact circuits.

With Icarus Verilog and vvp available, verify the included Verilog designs and every possible input. Use an empty output directory without `--verify` to generate the sources again from the released matched pairs.

```sh
python3 scripts/rtl_check.py evidence/rtl evidence/hdl --verify
python3 scripts/rtl_check.py evidence/rtl runs/generated-hdl
```
