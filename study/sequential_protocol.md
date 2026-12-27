# Follow-up on ordering mandatory checks

This is an exploratory addition to the [frozen comparison](rescue_protocol.md).
It was designed after the [rankings were public](https://github.com/nazeeh111/AutoResearch-X/commit/ee89c501376a735a6fa5a3da3eb553920d1a80c4).
The longer census was running. We had checked its progress and had not
examined its individual results or aggregates. We reuse those labels and
keep the original primary test. A separate mathematical claim concerns
every possible fixed Boolean matrix under the assumptions below.

## Risk question

Take a frozen list of N rejected candidates. Each needs all K equally
priced checks. Charge each queried pair once and credit only complete
positive certificates. Under a cap of B queries, how small can the
worst-case miss probability be if at least m rows qualify? A secondary
question asks how many priority rows we can guarantee to resolve under
that risk limit. The adversary knows the procedure and fixes the matrix
before independent randomization. No score magnitudes or other side
channels enter. Even when two checks have correlated results, one
purchase answers only one entry of this matrix.

Resolve the longest feasible protected prefix, then use a uniform random
permutation of the rest. Independently shuffle the K columns for each
row. Stop the row on its first necessary failure. Start a new row only
if all K checks would fit. See [implementation](../arx/sequential.py).
The proposed least favorable population has exactly m winners, with one
failure per other row. Use a uniform unknown failure location in each
such row and uniform winner positions outside the protected ranks when
possible. Compare with the best unrestricted adaptive query tree on the
small instances where the tree can be solved exactly. Also check every
label matrix at N = 3 and K = 2.

## Replay

Use the 136 existing, frozen history rankings. Evaluate budgets 33, 36,
48, 54 and 60 with K = 6, m = 5 and a 5% risk limit. These include
the proposed minimum, the whole-battery minimum and the original cap.
The mandatory screen and the shared reference still cost 784 training
units. Add 96 per funded check and count unused units against each cap.
Report expected hits, probability of any recovery and restricted work to
first recovery. Average over random permutations analytically. Compare
the proposed design with uniform rows, validation priority, fully greedy
history priority, the reverse history ranking, and fixed versus shuffled
checks. Keep the controls that have no worst-case guarantee. Show the
effect of dropping the assumption of a useful rank. Use the original
task aggregation. All additional contrasts are descriptive.

On the two earlier public learning-curve archives, split each of the
1,414 nonoverlapping slates of 48 in half in their published order.
Give every policy the same first two recorded validation points for each
of 24 proposals. Exclude the best four by their second value. Use the
same N = 20, ten seats, m = 5 and 5% risk limit. Here a check is a
single archival endpoint. Compare ranking the rejects by validation
value, improvement from the first observation, and the reverse of
validation priority. Break score ties by candidate index. Evaluate
uniform sampling, ranked sampling, the largest fixed protected prefix
and greedy selection. Use the published held-back reference thresholds.
Report by archive, with equal weight per task and within-task means.
Include all task-level results. Endpoint and prefix counts are work
units here. They do not imply equal processor time. No run on these
archives counts towards the independent prospective sample.
