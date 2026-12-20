# Read an autoresearch campaign

Three distinct observations connect these experiments to Andrej Karpathy's [autoresearch](https://github.com/karpathy/autoresearch). They answer different questions.

| Observation | What can be checked |
| --- | --- |
| [Published H100 history](../evidence/upstream-history.json) | Validation changes and the retained sequence of training edits |
| [Unmodified launcher](../evidence/karpathy.json) | Whether the pinned upstream training environment could run here |
| [Greedy control](protocol.md#search-and-selection) | How keep-or-discard selection fares with the same proposer, task and allocation as the other six policies |

## Inspect the original results

```sh
./reproduce history
```

This reads the [H100 experiment log](https://github.com/karpathy/autoresearch/blob/6c087cb5e2185879fc7fe0426336b95e5fb65275/results.tsv) at the specified Git object, fetching a short history when missing. It verifies the input digest, follows the parent of each kept edit back to the [starting trainer](https://github.com/karpathy/autoresearch/tree/500114a035cb63a4fc1829036e064b22870c61b4), checks that only `train.py` changed in those commits, and compares the final tree with the [last kept trainer](https://github.com/karpathy/autoresearch/tree/438a26e2c330743b9418bb5a861ff9af2f18fc89). The code reads Git objects without running any of them. Use `--repo PATH` to check an existing clone containing this history.

There are 125 attempted edits after the baseline. The log lists 22 keeps, 102 discards and one crash. The lowest recorded validation loss is 0.969686 bits per byte, reached at edit 118, from 0.997900 initially. One lower score was discarded. The [native instructions](https://github.com/karpathy/autoresearch/blob/6c087cb5e2185879fc7fe0426336b95e5fb65275/program.md) permit a judgment about simplicity. The log alone cannot establish the reason. Discarded edits need not remain on the surviving branch. We verify the kept sequence and the log contents, without asserting the discarded code can be recovered.

## Read a local results file

```sh
./reproduce history --results path/to/results.tsv
```

This mode needs no network or Git history. Supply the native five-column file with one kept baseline. The reader preserves the reported choices and excludes crashes when selecting the lowest validation score. It prints aggregate numbers and a digest. Descriptions and local commit IDs stay out of the summary.

One adaptive validation series cannot supply fresh paired runs in two settings. The reader leaves confirmed gain, time to a confirmed target and total cost unknown. It cannot create a patch, a calibration bank or a confirmation receipt. The two studies use different models, inputs, hardware and proposals. Comparing the magnitudes of the two losses would be misleading.

## Try the original training environment

On an authorized NVIDIA host with the pinned data, tokenizer and compatible CUDA tooling already prepared, follow [the reproduction guide](reproduction.md). The [launcher](../scripts/upstream.py) verifies the untouched training, preparation, instruction and lock files before and after the command. Its pinned main revision differs from the H100 branch. The locked PyTorch build could not run on the measurement Mac. No upstream run is counted toward the matched campaign results.
