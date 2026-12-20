# Compare at the same spend

Separate two questions. How long did these jobs actually take? What could a user have deployed by a common deadline if each campaign had the same reservation?

## Observed cost

`python3 -m arx analyze evidence/dispatch` reads the ledger and the measured worker timings. Every campaign includes both reproductions of the incumbent, proposals, short tests, any continuations, failed jobs, longer baseline and candidate pairs, scoring, checkpoint transfers and worker overhead. Proposal inference and the time to choose, retrieve and schedule are recorded separately. Ranking tokens include padded calls made for parity. Process memory is a high-water mark when available. It can include earlier jobs served by the same worker. The model file and the controller's resident memory are separate.

For method comparisons each method bears the full pilot cost amortized across its repeats. For joint totals the observed study time includes calibration once. Reused pilot work is listed separately in `prior_sunk_s`. Shared real time on a busy host, user-specified price estimates and actual external payments are different quantities. See the [measurement exclusions](protocol.md#measurement-and-inference). The stored local rates are zero, so dividing a gain by a real dollar payment is undefined.

### A missing response

One local model request in the primary byte study had no observed reply after a controller interruption. The original ledger debited 3,525.15 seconds to the open intent, including downtime. Its gross time exceeds the 3,600 s campaign ceiling when combined with earlier jobs. The search received no further work and the method received no score for that block. All other charges remain in place. See [the incident record and comparison plan](followup.md).

The cost CSV and per-campaign wall times retain the gross debit. The reported active total subtracts the overhead component of recovered jobs, including any actual worker setup during the unobserved interval. This estimate cannot recover unknown inference time, token usage or utilization. The raw ledger, recovered overhead and adjusted total are available separately. In the complete-block sensitivity analysis, misses count for the entire cap in the capped mean wait. This policy leaves the time among hits and the original failure denominator visible.

## Simulate a fixed reservation

```sh
python3 -m arx price evidence/dispatch --seconds 120 --hourly-usd 2 --proposal-usd 0.005
```

These example prices are hypothetical. No model is called. All dispatch campaigns are assigned 120 seconds and nine proposals. Each reservation costs about $0.1117 under these prices, even if some time or calls go unused. In the dashboard's **Comparison** view, move the deadline or change the prices to explore the same calculation. The points open individual decisions. The exercise cannot change a stored choice.

Only a completed decision at or before the deadline can count as a target hit. The mean time among hits omits misses and must be read with its denominator. Capped waiting time charges the full deadline for any miss. A rejected proposal contributes zero improvement. If a campaign misses the deadline, it earns zero improvement, even if a later result looks good. No new trials are inferred from leftover time. A baseline that meets the target in both settings can still give a target hit after rejection.

The comparison uses a fixed-price slot. The accounting identity is

```text
reserved cost = seconds × hourly price / 3600 + proposal slots × flat price
deployed gain = 0 on rejection, missing evidence or late arrival
mean gain per reserved dollar = sum of deployed gains / sum of fixed reservations
```

Use `--seconds` at or below the original ceiling. The simulation truncates delivery, holding the measured work path fixed. It does not reoptimize a scheduler for a new budget or impute faster hardware. Paired intervals resample campaign blocks. In the effect table a positive gain or hit-rate difference favors the first method. A negative wait difference favors the first method.

## Which timers enter the total?

The per-policy cost table estimates what each policy would pay on its own. Summing those rows would count a shared pilot several times. The separate accounting inventory counts each job once, including each calibration bank once. The imported packing pilot enters through its matching history. A new search bank in a repeat is new work. Each interrupted attempt remains visible alongside any separate repetition.

The inventory includes the eight scheduled panels, the additional byte block, reranking, the cross-corpus experiment, storage recovery tests, three repeatability launches, recorded independent checks, the unchanged training environment probe, and the specified diagnostic and checkpoint audit timers. Later reruns of verification commands do not change this historical count. The sum excludes preparing datasets, exploratory setup checks, software development, publication, external review, and any computation for which the recorded tools produced no timer.

- `ledger_s` is the gross timer debit. `estimated_active_s` subtracts `recovered_overhead_s`. This is the entire overhead on recovered jobs, including any real work during an unobserved interval. It cannot distinguish actual downtime from unobserved setup or computation.
- Training, scoring, inference, memory and scheduling are separated where available. The `unsplit_s` column holds timers for activities without a component breakdown. These seconds enter the total once. Phase clocks may have different resolution and may overlap.
- Known training tokens include documented partial steps. Known proposal tokens count replies with measured token counts. An outstanding call can consume its slot without returning a token count. A seeded proposal can cost time without using any model tokens.
- Worker memory is a per-process peak in bytes where available. The aggregate peak is the largest reading. It cannot estimate simultaneous resident memory across processes. Neither external hardware rental nor paid proposal service was used.
- A fixed reservation is a separate simulation. The recorded execution prices are zero. The dollar scenario in the report fixes a price of $1 per hour without a proposal fee to make missed deadlines and unused time comparable.

The published checkpoint audit timers measure the completed verification passes. A first attempt to score the primary archive stopped after the progress log reported 200 of 448 distinct files. It left no completed score receipt or elapsed time. The replacement archive was compared byte for byte with the original. The unfinished audit is unmetered overhead outside the totals. It introduced no new training or proposal call.
