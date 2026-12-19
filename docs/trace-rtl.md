# Train and check a trace-to-RTL decoder

The input is a trace of eight address-value pairs. The model predicts the eight output bits of a three-input Verilog lookup table. This generated task has a simple exact solution by permutation. It exercises training, transfer and hardware checking on data we can redistribute. It does not establish performance on a larger RTL corpus or an external checkpoint.

## One failure, all eight inputs

The seventh circuit in the [first original candidate batch](../evidence/hdl/final-00-candidate.v#L27-L30) takes the trace `0110203041516071`. Reading it as pairs gives `01 10 20 30 41 51 60 71`, where the first character in a pair is the decimal address. Input `001` is address one.

| Input | 111 | 110 | 101 | 100 | 011 | 010 | 001 | 000 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Required | 1 | 0 | 1 | 1 | 0 | 0 | **0** | 1 |
| Generated | 1 | 0 | 1 | 1 | 0 | 0 | **1** | 1 |

The model generated `8'b10110011`. The required word was `8'b10110001`. The batch achieved 315 correct outputs out of 320, but only 35 of 40 complete circuits were correct. Icarus Verilog compiled and ran the saved modules for every input. The [trace and simulation receipts](../evidence/hdl/truth.json) cover four checkpoints from the first matched seed in each setting. They contain 160 circuits and 1,280 input checks.

## What held up

Two shuffled blocks each compared four policies on a shared CPU. Each started from two reproductions of the reference recipe, then used nine 24-update proposal slots and a common seeded ranker. No proposal language model was used here. Every frozen recipe and the baseline were retrained at 144 updates for five seeds per setting. The shift reversed the trace order and changed the test functions. One seed covers 40 held-out functions in a setting. The 400 circuit checks in each table cell include repeat observations of the same functions across ten starts.

| Recipe source | Original loss | Exact / 400 | Shifted loss | Exact / 400 |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 0.02742 | 384 | 0.05338 | 368 |
| Greedy | 0.05213 | 361 | 0.10470 | 326 |
| Tuned Parzen | 0.07583 | 339 | 0.10715 | 309 |
| OpenEvolve archive | 0.06481 | 354 | 0.14211 | 293 |
| Recall and scheduling | 0.04475 | 375 | 0.06140 | 353 |

These are [raw nomination losses and counts](../evidence/analysis/rtl-circuits.json). The threshold uses teacher-forced bits per output bit. All eight campaigns kept the baseline, so the [selected scores](../evidence/analysis/rtl.csv) agree across methods. Four campaigns reached the fixed target of 0.05 in both settings with that retained recipe. All 160 long jobs finished. A second scorer loaded [100 distinct final states](../evidence/weights/rtl.json) and reproduced every loss to within 2 × 10⁻¹⁶. Scoring and checking the archive took another 599.16 active seconds. The panel took 13,849.65 active seconds including calibration.

![A positive short advantage disappears over 144 updates, followed by negative transfer](../media/rtl.png)

The order between baseline and candidate reversed in 55 of 80 fresh development comparisons between steps 24 and 144. Among distinct nominees it reversed 50 times in 120 comparisons. Both candidates with positive average gain on the original final test became worse on the shift. The pictured archive candidate gained 0.00590 bits on average at the original test and lost 0.04797 on the shift. Even its original setting had a losing seed.

## Reproduce

```sh
python3 -m arx explain evidence/rtl r001-openevolve
python3 -m pip install '.[train]'
python3 -m arx rescore evidence/rtl r000-arx
python3 scripts/rtl_check.py evidence/rtl evidence/hdl --verify --table evidence/analysis/rtl-circuits.json
./reproduce fresh rtl
```

The simulator command needs Icarus Verilog and vvp on PATH. The fresh launcher needs the [comparison environment](reproduction.md). To run only the joint policy without the third-party population package, use `python3 -m arx run examples/rtl/plan.json --out runs/my-rtl`. [Checkpoint archive and cold reconstruction](checkpoints.md)

## Repeated from the published checkout

A clean public checkout at [f03b17e](https://github.com/nazeeh111/AutoResearch-X/commit/f03b17eaa82bf49b82846daf1ee8ab3dca650ee6) ran all 20 baseline and candidate jobs again for `r000-arx`. Every score, every development curve point and all 20 final checkpoint hashes matched exactly. The independent run took 2,231.78 active seconds. Its decision retained the baseline and reached the absolute target. [Inspect the fresh measurements](../evidence/rechecks/rtl/r000-arx/readback.json).

```sh
python3 -m arx verify-recheck evidence/rtl r000-arx evidence/rechecks/rtl/r000-arx
python3 -m arx recompute evidence/rtl r000-arx --out runs/rtl-proof
```
