# Paired decoder applications

These are two case studies on known domains. They are separate from the
registered comparisons across unseen tasks. We used these corpora in an
earlier study. We make no population inference from either new slate.
The earlier results play no role in selecting recipes or setting the stopping rule.

## Question

Can a rule fitted on validation curves from tabular data recover useful
decoder configurations? Is it better to observe two starts or to run a
single start twice as long? Use one slate of 48 distinct recipes per task
sampled uniformly without replacement from the original Git scope,
excluding the baseline. Every policy sees the same proposal order. There
is no language model or paid inference. Use a single CPU thread.

Run the frozen curve-only forecast with adaptive exchange and each of its
four fixed depths. Include the equal-cost halving schedule and point-score
ranking with five nominations. Compare the latter to a single-seed control
which doubles each search interval. For the other arms every observation
averages two paired development seeds. Selection sees only the requested
prefixes. The evaluator shares identical training histories across arms and
charges each arm in full. The single-seed control observes only every second
score. It uses the first of the two development seeds.

## Accounting

A unit is four optimizer updates on next-byte prediction or three on
trace-to-RTL lookup tables. The terminal horizon is 48 units. Reproduce the
two-unit baseline twice on each development seed before exploring. Allocate
1,527 paired units to exploration and confirmation. Each nomination costs
ten clean starts of 48 units. The common terminal baseline gets the same
ten starts. Hence each policy pays 8 + 2 × 1,527 + 480 = 3,542 units
per task. Each reserves at least three full candidate tests. Count
optimizer work equally and report actual evaluation, training, policy
and storage overhead separately. Wall time is subject to host contention.
The original example plans supply training settings, scopes and promotion
rules. Their smaller campaign budgets are superseded here. The physical
worker limits for this application are four hours for search and twelve
for confirmation across both tasks, with no paid calls. Stop and report
incomplete work if a worker fails or exhausts the limit.

## Decision

Seal both slates, all nominations, the forecast, execution sources and
scoped recipe blobs before starting either terminal panel. Retrain the
union and baseline on five new paired seeds in both settings, from zero.
Use the same seed across settings per pair. Reread the original input and
recompute the loss from each checkpoint with a separate float64 NumPy
forward pass. Require agreement within 0.00002 bits. Use the independent
value in the decision.

For next-byte prediction change both text and context length on transfer.
For the lookup tables change the held-out functions and reverse the trace
order, including in transfer training. Count an improvement only when
**each** of ten paired differences exceeds the original margin of 0.003
bits per byte or 0.0001 bits per output bit. Keep the baseline on failure.
Also report the first passing nomination in policy order and its target
status. An exact RTL circuit match is a separate diagnostic. Better
teacher-forced loss does not imply a correct circuit.

Publish receipts, all qualifying diffs and one reproducible checkpoint
pair (first passing exchange nomination, first seed, ordinary setting)
per successful application. For an unsuccessful application publish the
corresponding baseline and first rejected nomination for inspection.
The local run retains every model and optimizer state.
