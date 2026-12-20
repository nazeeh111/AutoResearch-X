# From one short run to a confirmed training change

The job is next-byte prediction. A smaller number means the decoder needed fewer bits to predict each byte. The experiment uses a 70,656-parameter causal decoder with two transformer blocks and a fixed-size input budget. The plans use the same training recipe and trusted evaluator. They differ only in the selected device.

| Device | Configuration | Evidence in this release |
| --- | --- | --- |
| CPU | [Measured plan](../examples/nanochat/plan.json) | Local training, paired tests and timing |
| One NVIDIA GPU | [CUDA plan](../examples/nanochat/cuda.json) | Configuration validated. No GPU run on this host |

## Run on a single device

Use the full Git checkout and a Python 3.12 environment with the training dependencies. A GPU run requires a compatible CUDA build of PyTorch and an authorized device. The example budget assumes a local unbilled device. For a billed device, configure the hourly rate, any flat proposal fee and a maximum for the whole study in an operator-owned copy. Configure an external hard cap on the provider. The optional [worker protocol](adapters.md#local-and-remote-execution) supports a trusted SSH host.

```sh
python3 -m pip install '.[train]'
python3 scripts/prepare.py text
plan=examples/nanochat/cuda.json
export CUDA_VISIBLE_DEVICES=0
python3 -m arx inspect "$plan" --repo .
python3 -m arx probe "$plan" --repo . --timeout 300
```

For CPU, use `plan=examples/nanochat/plan.json` instead. The probe checks two independent starts, a continuation and a fresh longer run on development inputs. A probe is billed separately from a subsequent campaign. If the requested device is unavailable, the probe must stop before the search. All names and paths below assume the repository root as the working directory.

```sh
python3 -m arx run "$plan" --out runs/device-study --seed 2027 --freeze-only
python3 -m arx status runs/device-study r000-arx
python3 -m arx resume runs/device-study
python3 -m arx replay runs/device-study --trace r000-arx
```

The default is one joint policy with a seeded ranking function. This example demonstrates the mechanism. The [pinned CPU comparison](reproduction.md#launch-the-pinned-panels) instead uses the same local Qwen3 ranker for all seven policies in six blocks. Timing and floating-point behavior may differ across machines. The released tests are public, so use fresh holdouts for a new research claim.

## Trace the first joint campaign

The two baseline screens both scored 4.25640 bits per byte after 32 updates. Trial `s007` explored a recipe outside its parent's local neighborhood and scored 3.75434. Trial `s012` restored that state and continued to 64 updates, reaching 3.48801. That development reading was below 3.5. A target hit still required a new measurement at 192 updates per job.

The [frozen recipe](../evidence/bytes/freeze.json) changed the activation, annealing strength, second-moment coefficient, learning rate and warmup together. The comparison supports the entire [patch](../evidence/bytes/patches/r000-arx.patch). It cannot attribute the improvement to a single field.

| Fresh paired jobs | Baseline | Candidate | Target |
| --- | ---: | ---: | ---: |
| Original text and context, five seeds | 3.54808 | 3.43156 | ≤ 3.5 |
| Changed text and context, five seeds | 3.51609 | 3.39700 | ≤ 3.5 |

Every one of the ten paired reductions exceeded 0.003 bits per byte. The smallest was 0.07554. A standalone campaign required 2,644.98 measured seconds including 54.66 seconds for its share of calibration. This is a single case. Compare it with [all attempted campaigns](../evidence/analysis/bytes.csv) before choosing a policy.

```sh
python3 -m arx explain evidence/bytes r000-arx
python3 -m arx status evidence/bytes r000-arx --job s012
python3 -m arx status evidence/bytes r000-arx --job final-00-candidate
./reproduce evidence/bytes --trace r000-arx
python3 -m arx patch evidence/bytes r000-arx --repo . --out runs/confirmed.patch
git apply --check runs/confirmed.patch
```

The first original pair uses seed `59511588`. Its baseline and candidate scores are 3.49832 and 3.39795. The candidate checkpoint starts with `2623b7fc`. Inspect its learning curve and cost in the [source trace](../evidence/bytes/traces/r000-arx.json). To measure again after preparing the corpus, run

```sh
python3 -m arx rescore evidence/bytes r000-arx --data work/data
python3 -m arx recompute evidence/bytes r000-arx --data work/data --out runs/bytes-proof
python3 -m arx verify-recheck evidence/bytes r000-arx runs/bytes-proof
```

The first command loads the four reference states retained with the Git tree. The second starts all 20 jobs from scratch. The last compares the new ledger to the original. See [checkpoint checks](checkpoints.md), the [decision protocol](protocol.md) and [total costs](costs.md).

## Training the same recipe again

A clean clone of [04aadbe](https://github.com/nazeeh111/AutoResearch-X/commit/04aadbef7484846bad1161a2e9941b2648ee4d38) traced the promotion and checked the patch against the target Git file. It then repeated all 20 confirmation jobs from step zero. Every held-out score, development curve point and final checkpoint hash matched exactly. The [independent receipt](../evidence/rechecks/bytes/r000-arx/readback.json) records 983,040 training tokens in 2,046.78 additional seconds with no proposal calls. The complete [new ledger](../evidence/rechecks/bytes/r000-arx/traces/r000-arx.json) includes each cost and checkpoint digest.

~~~sh
python3 -m arx verify-recheck evidence/bytes r000-arx evidence/rechecks/bytes/r000-arx
~~~

## How often did the early ordering fail?

Between 32 and 192 updates, 21 of 380 candidate-versus-baseline comparisons reversed on development text. The order between distinct nominees in a common block, setting and seed reversed in 289 of 1,010 comparisons. These pairs share runs. They measure instability and cannot be treated as independent replications.

On held-out measurements, 36 nominations improved the mean in the original setting. [One archive nomination](../evidence/bytes/traces/r005-openevolve.json) reduced loss by 0.01964 bits per byte on the original test and increased it by 0.00854 after the shift. The baseline was retained. See the [separate change of book and model](transfer.md) for a further test of the first block's recipes.
