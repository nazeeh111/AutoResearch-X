# Checking the model independently

A chain of receipts can catch a changed file. It cannot detect the same computation being wrong in two replays. This release uses three additional checks.

1. **Train again.** A new checkout reconstructs the frozen assignment and repeats 20 jobs starting from update zero. Scores, checkpoints and development readings can be compared directly. This still uses the original training implementation.
2. **Load only the weights.** The archive checker verifies every tensor, restores the model without running training code from a candidate, and computes log probabilities with a separate double-precision reduction. For RTL it also checks greedy bit predictions. The [circuit test](trace-rtl.md) runs a Verilog simulator over every possible address in a complete batch.
3. **Reimplement the forward pass.** The [reference model](../scripts/reference_forward.py) uses NumPy matrices in float64. It does not import the controller, training model or split builder. It performs root-mean-square normalization directly, implements rotary positions as complex multiplication, computes a triangular causal softmax explicitly and gathers the target log probabilities. A regression test changes later tokens while requiring all earlier outputs to remain identical.

## Inputs and limits

The reference implementation verifies and slices the two source Git blobs separately. The byte test uses PyTorch only for its seeded integer generator to reproduce the sampled windows. Logits and loss calculations are independent of PyTorch operators. The cross-corpus test reconstructs 8,192 consecutive predictions using a separately derived offset. The RTL test reconstructs the 40 original or shifted truth tables from the prescribed permutation and address order.

All implementations share input definitions, the saved weights and their provenance. Reusing the generator fixes which examples are tested. This is a numerical check of the released model and test, with no independent claim about corpus quality or the validity of the search objective. The separate CPU reruns are the checks that exercise training from scratch.

For each archive, examine every completed job, including successful jobs in campaigns with missing endpoints. Identical states at the same seed, setting and activation share one evaluation. Check every job's target count and require absolute loss agreement within 0.00003 bits per predicted symbol. Recompute the strict paired margin and the absolute target from the float64 scores. For the novel, check the five-seed rule. Every verdict must agree even when numerical differences fall below tolerance. No call is made for an unobserved endpoint. No model proposals are requested.

## Reproduce

The [published scores](../evidence/reference/) are sufficient for the offline decision check. For a fresh forward pass, install the pinned training dependencies, prepare the public input and use `./reproduce checkpoints rtl bytes --out .` to fetch the two [checkpoint archives](checkpoints.md) for this example.

```sh
python3 scripts/score_archives.py rtl
python3 scripts/score_archives.py rtl --archive rtl-checkpoints.zip
python3 scripts/prepare.py text
python3 scripts/score_archives.py bytes --archive bytes-checkpoints.zip
```

Other panels are `followup`, `readout`, `outage` and `novel`, with matching archive names. For the novel, first run the novel weight check with `--rescore` to fetch the pinned book. An inventory comparison verifies a released calculation. Supplying `--archive` calculates the forward pass again and compares the result to the recorded double-precision scores. Timing covers the original reference evaluation for each panel and is additional to the campaigns.

## Numerical results

Across six archives the independent implementation evaluated 2,553,856 prediction targets in 1,262 scored jobs. The largest discrepancy was 0.000000382 bits per predicted symbol. All 64 complete decisions agreed. The counts include repeated baselines, the separate recovery study and seven cross-corpus threshold tests. They are checks of the implementation, not independent estimates of policy quality.

| Panel | Distinct files within archive | Job scores | Complete decisions | Largest absolute difference |
| --- | ---: | ---: | ---: | ---: |
| [Byte model](../evidence/reference/bytes.json) | 448 | 795 | 38 | 4.59 × 10⁻⁸ |
| [Separate block](../evidence/reference/followup.json) | 48 | 78 | 2 | 3.00 × 10⁻⁸ |
| [Final selection](../evidence/reference/readout.json) | 109 | 109 | 5 | 3.75 × 10⁻⁸ |
| [Recovery](../evidence/reference/outage.json) | 80 | 80 | 4 | 4.59 × 10⁻⁸ |
| [New book](../evidence/reference/novel.json) | 40 | 40 | 7 | 2.55 × 10⁻⁸ |
| [Trace to RTL](../evidence/reference/rtl.json) | 100 | 160 | 8 | 3.82 × 10⁻⁷ |
