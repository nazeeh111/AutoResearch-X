# Can parallel evaluation preserve the serial purchases?

This supplement is exploratory. We knew the two census outcomes when we
designed it. The question concerns the order of buying fixed checks,
with equal total training work and the same selected cells on each draw.

## A simple rule

1. Draw the [sequential audit](../arx/sequential.py) once, keeping a
   separate permutation of necessary checks for each trial.
2. Admit trials in the drawn order. Reserve a full battery for each.
   Whenever a trial ends, credit its unused checks. Spend each new full
   battery of credit on the next trial in the draw.
3. Among admitted trials, any worker can take the next available trial.
   Use at most one worker per trial. Return at its first failed check
   or after all checks pass. Finish every admitted trial.

If the costs to decide the first rows are `c_1, ..., c_j` and each is
at most `K`, the serial audit attempts row `j+1` exactly when
`c_1 + ... + c_j + K <= B`. An admission replaces some unknown costs
in this condition by their upper bound `K`. This can only delay a start.
Once all earlier admissions finish, every such cost is known. The
admissions therefore stop at exactly the serial frontier. Each row
uses the same sequence of checks until the same answer. Even the cell
set and the total bill agree on every completed draw.

The rule also admits as many rows as possible without speculation.
If there is insufficient credit, an outcome consistent with the
observations can make every unfinished row use all remaining checks.
The serial run could then stop before the next row. Any check on it
could have been wasted. This argument assumes arbitrary fixed outcomes,
no information about unmeasured cells, equal prices and no missing jobs.

## Replay on all 216 slates

We used 256 paired draws per slate with seed 712047 and a distinct
stream per slate. The first census uses the minimum of 33 checks to
protect groups of five and the second uses 73 to protect a single
winner. Both use the frozen historical admission priority.

For one worker compare time to first win in draw order against selecting
the best funded rank by history, validation, slope or reverse history.
Charge the cap for a miss. For four workers compare history priority with
or without a barrier after each batch. Assign one time step per check.
Every method has to preserve every selected row, including the failed
ones, and uses the same check prefixes. [Results](results/rescue/funded.json)
include all table means. The intervals resample table means in pairs
20,000 times. These are estimates from simulated orders on real outcomes.

## Timing actual fits

After seeing that replay, fix the following diagnostic before the
first timing comparison. Take slate zero from each of the 27 tables.
Use one new shared draw per table, with seed derived from 27031 and
the slate key. Shuffle table order and balance all six permutations
of the three arms, cycling through a shuffled list. Each arm gets
four worker threads and the same six independently refitted references.
Use the same network, paired seeds and scoring as in that table's census.

* **Barrier** starts up to four funded trials by historical rank. Wait
  for the entire batch before dispatching any more.
* **FIFO** dispatches in admission order as worker slots open.
* **Priority** also dispatches as slots open, preferring the highest
  historical rank among admitted trials.

Measure complete candidate dispatch including thread startup, job
execution, independent NumPy scoring, synchronization and serial
reconciliation. Time the common reference passes and input preparation
separately. Record wall time, process CPU time, peak RSS and training
units. Verify the actual score, reference score, seed and state hash for
each paid cell against the original archive after execution. Report
total elapsed time, table wins, median paired time ratios and a paired
table bootstrap interval on each median. One run per arm and table
on a busy host cannot establish a reliable deployment speedup. Compare
FIFO with priority to separate overlapping work from ranking skill.

There is no new quality test or proposal. No data, weights or metrics from
these runs enter the forecast. Keep all failures. On an interrupted block
with an unresolved charge, stop and report it.

## Repeat on the other 189 slates

The initial timing diagnostic put asynchronous history first ahead of
the synchronized history batches on 23 tables, with similar elapsed totals
for asynchronous FIFO and asynchronous history. This motivates a separate
timing experiment. It uses the existing published recipes and seeds.
There is no new evidence about predictive quality.

Before starting, fix the remaining seven slates per table, both horizons,
the same four-worker controller and a fourth arm that waits for a full
batch **in FIFO order**. Shuffle the 189 groups with seed 27032. Cycle
through all 24 method permutations in a shuffled order. Use independent
draws derived from 27032 and each group ID. Retain the exact same
admissions, within-row check order and ending verdict in all four arms.
Keep the initial 27 slates out of the estimates.

The primary endpoint is the median over 27 tables of the ratio of
total elapsed candidate time for **asynchronous FIFO over synchronized
FIFO**. Sum all seven times within an arm and table before dividing.
Compute a paired percentile interval with 20,000 table resamples and
seed 27032. Values below one favor immediate dispatch. Run the
analogous comparison with priority, compare priority with FIFO in
both environments and report the paired CPU ratio for the primary
comparison as secondary outcomes. Report means or totals of both clocks,
training work, count of certifications and time to a first completed
success among slates which actually bought one. All arms buy the same
set, so that conditioning does not select for a particular scheduler.
For this descriptive first-success endpoint use the completion of the
last necessary score on the first passing trial, excluding the shared
setup and reference.

The charge ceiling for candidate and reference work is
`7 × [17 × 96 × (6 + 4 × 33) + 10 × 192 × (6 + 4 × 73)]` training
units. Include every failure. No extra trial, altered draw or choice of
horizon is permitted. A duplicate or missing comparison invalidates the
timing result. The host is shared, observation times may be correlated
and variation across machines remains unknown.

The 189 specifications (table and slate, horizon, method order, budget
and both hashes) from `study.throughput.roster(True)` have canonical
SHA-256 `916b74abd859b17723e3d643fa99e38de2dd5a0cdc232bddbc59138350947192`.
The maximum is 5,581,632 units. Run `./reproduce workers --train` to
measure both panels locally. Use `./reproduce workers` to verify the
recorded results without new training.
