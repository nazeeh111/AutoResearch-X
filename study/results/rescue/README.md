# Rejected-trial audit records

Run `./reproduce rescue` for a short trace, `./reproduce rescue --verify`
for all registered comparisons or `./reproduce rescue --train` to start
from the pinned public data. The short trace uses only the Python standard
library. It checks the saved draw and scores. The complete verification
also refits the priority model. The full repeat compares every proposal,
choice, curve, score and state digest.

## Which numbers should I use?

Use [comparisons.csv](comparisons.csv) for the 40 direction-aware
comparisons and [analysis.json](analysis.json) for per-task means and
raw signed differences. **Correction to the raw bootstrap output.**
The original helper counted positive differences as better for every
metric. Fewer training units to the first hit are better. Consequently
the original fields `better_tasks` and `worse_tasks` for `target_units`
are reversed. For example, compared with the fixed prefix, ranked took
less work on zero tables and more on nine. Eight tied. The corrected
table derives all counts from the per-task scores. All deltas remain
ranked minus control. The original scores, signed differences and
intervals are unchanged. The raw archives are retained for exact replay.

The registered primary estimate is +0.0691 initial qualifications per
group versus uniform sampling. Its paired percentile 95% interval is
[+0.0205, +0.1265]. The simultaneous band for this contrast across
**ten controls** is [−0.1386, +0.2767]. Use the `comparisons` family for
simultaneous bands. A `simultaneous` entry inside the raw `primary`
object uses only one contrast. After refill the difference was +0.0075
[−0.0058, +0.0240] before multiplicity adjustment. A simple slope
priority had higher point estimates at the same risk and assigned work.
These comparisons establish no general advantage for the historical model.

## Chain of evidence

| Record | What it contains |
| --- | --- |
| [Protocol](https://github.com/nazeeh111/AutoResearch-X/commit/2c455f26eff918033d74ac0053e77137ffa1c603) | Fixed outcomes, 17 additional tables and one primary comparison |
| [Freeze](https://github.com/nazeeh111/AutoResearch-X/commit/ee89c501376a735a6fa5a3da3eb553920d1a80c4) | [Screen receipts](screen.json) and [136 groups](screen.jsonl.gz) committed before new long evaluations |
| [Long assessments](exam.jsonl.gz) | 20,400 fresh state digests, seeds, both scores and timing, with a [stage ledger](exam.json) |
| [Secondary analysis](diagnostics.json) | Single and multiple reject risks, ranking sensitivity, measured clocks, earlier costs and the [exploratory sequential comparison](../../sequential_protocol.md) |
| [Archive orders](archive-orders.json.gz) and [estimates](archives.json) | Two prior archives, ten methods and 2,828 groups. Each reverse control reverses the whole ordered list, including tied IDs. Quality remains on the scale of the individual architecture collection. |
| [Packing](packing/) | [Public freeze](https://github.com/nazeeh111/AutoResearch-X/commit/eb4c2ca4bbe726ee2d26ddc22b8bc591839c11c7), 32 paid candidate checks and two example patches on generated streams |
| [Single-winner follow-up](../../rare.md) | [New protocol](https://github.com/nazeeh111/AutoResearch-X/commit/323fd5cd857343dfdf5d43d8d76ea7893d55dc2e) and [80 frozen groups](https://github.com/nazeeh111/AutoResearch-X/commit/7eed0cdad8198499a516c07261ed978e28fced27) on ten further tables |

Three tables (boxing1, backache and hepatitis) account for 292 of the 380
qualifying rejects. Their final blocks have 15 and 15, 22 and 23, and 19
and 20 rows respectively. Six restarts share two assessment blocks.
The bootstrap uses tables as its units. On 84 of 136 groups there was
nothing to recover. A 5% limit for missing five winners need not protect
one winner. These benchmarks measure search behavior and cannot validate
medical, credit or other decisions about people.

For the live example run `python3 -m examples.packing.retest`. To check the
published draw, run `python3 -m examples.packing.retest --out study/results/rescue/packing --verify`.
The evaluator regenerates each score on verification or resume.
The two accepted recipes tied on bin counts across all 288 final streams.
Trial 12 implements ordinary best fit. Count qualifying recipes separately
from distinct algorithms. The patches are never applied to your checkout.
