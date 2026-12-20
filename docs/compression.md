# What did the compressor beat?

The [registered plan](../examples/compression/plan.json) used compression level 1, a 12-bit window and memory level 5. It gave each short test 16 chunks and each confirmation 96 chunks. All decoders had to recover every input byte. Each of three blocks ran seven policies, with five fresh seeds in each of two text settings. The training controller and test permissions apply to this non-neural task as well.

**Nineteen of 21 selected edits cleared the configured margin. None cleared it against the zlib default on all ten pairs.** The comparison with a stronger starting point was added after the panel finished. It cannot revise a recorded decision. There were no failed jobs on this task. No campaign met the target of 0.55 in both settings. The shifted 512-byte chunks kept the mean above that threshold.

| Policy | Promotions | Mean selected fraction |
| --- | ---: | ---: |
| Joint | 3/3 | 0.562320 |
| Greedy | 3/3 | 0.562340 |
| Parzen | 3/3 | 0.562331 |
| Archive | 3/3 | 0.565303 |
| Recall | 3/3 | 0.562334 |
| Fixed | 2/3 | 0.566980 |
| Schedule | 2/3 | 0.569941 |

Fractions are compressed bytes per input byte. Lower is better. The joint method gained about 0.000020 over Greedy. Three observed blocks are a poor basis for extrapolating that difference. [Per-campaign outcomes](../evidence/analysis/compression.csv) and [uncertainty estimates](../evidence/analysis/compression.json) retain the precision used in the decisions.

## A reference outside the search space

The [first joint patch](../evidence/compression/patches/r000-arx.patch) increased the level to 9 and window size to 15. A simpler question is how much of the gain an ordinary call to zlib already delivers. The default memory level of 8 is outside the finite list of allowed edits.

An independent program rebuilt the 30 seed and setting streams, checked 420 original outputs and measured two more configurations using the one-shot zlib interface. Each reference uses the exact same sampled chunks as the corresponding candidate. Repeated streams count once for the means below. The extra audit took 171.86 seconds on the same CPU and used no proposal calls. These are reference settings, with no search budget.

| Reference on zlib 1.2.12 | Original, 4,096-byte chunks | Shifted, 512-byte chunks | Promotions with a better mean | Promotions clearing every pair |
| --- | ---: | ---: | ---: | ---: |
| `zlib.compress(block)` | 0.489123 | 0.635548 | 5/19 | 0/19 |
| `zlib.compress(block, 9)` | 0.489084 | 0.635548 | 0/19 | 0/19 |

A better mean requires a strict reduction in the average of both settings. Clearing every pair requires a reduction greater than 0.00001 for every matched seed. All measured outputs passed lossless decoding. See the [byte counts, reference settings and per-campaign comparisons](../evidence/analysis/compression-reference.json).

```sh
./reproduce check --study compression --tables
python3 scripts/prepare.py text
python3 scripts/compression_reference.py --data work/data
```

The first command uses only public ledgers and byte counts. The other commands obtain the pinned corpus and rerun the measurements with the recorded zlib runtime.

## Clean replay of a promotion

A new clone of [58a948f](https://github.com/nazeeh111/AutoResearch-X/commit/58a948f52010d45d5e20831b47449f41319ed876) traced the first joint decision to trial `s006`. The patch passed `git apply --check`. Re-executing its 20 fresh role measurements reproduced all scores exactly and independently reached the same promotion, while missing the target. The [readback](../evidence/rechecks/compression/r000-arx/readback.json) includes separate costs. Replay the extra record offline or rerun the jobs with the corpus prepared.

```sh
python3 -m arx verify-recheck evidence/compression r000-arx evidence/rechecks/compression/r000-arx
python3 -m arx recompute evidence/compression r000-arx --data work/data --out runs/compression-proof
```
