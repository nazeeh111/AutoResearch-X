# Search over a small program

An online packer must place each incoming item before it sees the next. A wrong answer that overfills a bin or drops an item is invalid. The goal is to minimize the number of bins above a simple lower bound, the total item weight divided by the bin capacity and rounded up.

[The deployable program](../examples/packing/program.py) uses a small expression tree to choose among feasible bins, opening a new one when necessary. The initial expression is `(0 − index) + (0 + 0)`. Maximizing it chooses the earliest feasible bin, the first-fit rule. A proposal can change any of four input names or three arithmetic operations. There are 512,000 syntactic possibilities, including equivalent expressions. No candidate can access future items, alter the capacity or change the score.

[The evaluator](../examples/packing/evaluate.py) uses a separate interpreter. It checks bin indices, item count and capacity from the returned assignment. The tests compare two implementations over 256 generated programs and reject deliberately infeasible assignments.

## Run it locally

Use the included Python files in a Git clone. The commands below need no third-party Python packages.

```sh
python3 -m arx probe examples/packing/plan.json --evaluator examples/packing/evaluate.py
python3 -m arx calibrate examples/packing/plan.json --evaluator examples/packing/evaluate.py \
  --seed 80201 --out runs/prior
python3 -m arx run examples/packing/plan.json --evaluator examples/packing/evaluate.py \
  --prior runs/prior --policies fixed memory schedule arx --out runs/pack
python3 -m arx explain runs/pack r000-arx
```

Check the local implementation on an ordinary input.

```sh
python3 -c 'from examples.packing.program import pack; print(pack([40, 70, 25, 50, 10]))'
```

A confirmed change is a portable patch to the seven literals. Review it and test the specific project before deployment. The controller never applies it automatically.

## Comparison protocol

Use the [registered plan](../examples/packing/plan.json) with pilot seed 80201 and an independent study seed 80207. The pilot includes 12 development trajectories with 5 and 10 streams. Its recorded cost is included in each method's standalone allocation. Use the pilot as a prior for six shuffled blocks of all seven methods regardless of the development screen. The proposal source is the same seeded ranker in each arm. Each search gets two baseline checks and 12 slots of five streams each. A final run evaluates 30 new streams. Original streams contain 40 items with integer sizes sampled uniformly from 8 through 65. Shifted streams contain 60 items from a seven-size catalog. Each bin has capacity 100.

The fixed target is a mean of at most 1.1 excess bins in each setting. Deployment requires a reduction greater than 0.01 excess bins in every matched pair across both settings. Neither the lower bound nor the observed best rule certifies the optimum. The search space excludes looking ahead, opening a bin while an item fits and rearranging earlier choices. All streams are generated. A successful rule here would require new evaluation on real orders.

## What survived

One of the 42 candidates qualified. The scheduler without recall found [this patch](../evidence/packing/patches/r002-schedule.patch) in the third block. Its priority reduces to the number of items already in the bin minus free space. For any feasible bin, free space is at least one and the exact-fit indicator is at most one. The maximum of the two in the patch is therefore always free space.

The [deployment check](../scripts/check_packing.py) applies that specific reviewed patch in a temporary Git repository. It compares the deployed code with the independent interpreter and the simplified rule, then checks every assignment. Across 300 streams of 15,000 items, the change used 5,817 bins compared with 5,842 under first fit. As a post hoc check, conventional best fit also used 5,817 bins with different assignments in 64 streams. The new expression did not improve on that aggregate count. Its shifted mean excess of 1.14 missed the 1.1 target. All six campaigns using both recall and scheduling retained first fit.

```sh
python3 scripts/check_packing.py --verify
python3 -m arx explain evidence/packing r002-schedule
```

[Recorded comparisons](../evidence/analysis/packing.csv) · [Assignment totals and digests](../evidence/analysis/packing-deployment.json)
