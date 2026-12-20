# Experiment records

Each directory holds the exact plan, immutable input blob, history, calibration, search and confirmation records, freeze, decisions and an inventory of published artifacts. Per-campaign observations are in `traces/`. Each record names the scored recipe, seed, interval, hypothesis or role, measurements and charge. Only promoted edits appear in `patches/`. The original target remains unchanged.

| Panel | Evidence | Scope |
| --- | --- | --- |
| [Separate byte follow-up](followup/) | [Campaigns](analysis/followup.csv) | [Four nominations, two confirmations, five incomplete campaigns](../docs/followup.md) and [partial checkpoints](partial-work/followup/) |
| [Text compression](compression/) | [Campaigns](analysis/compression.csv) | [Default and level-9 zlib](../docs/compression.md) compared on the same 30 streams |
| [Trace to RTL](rtl/) | [Campaigns](analysis/rtl.csv) | [Trained lookup tables](../docs/trace-rtl.md), [circuit counts](analysis/rtl-circuits.json) and [Icarus simulation](hdl/truth.json) |
| [Dispatch](dispatch/) | [Campaigns](analysis/dispatch.csv) | Generated job streams, custom agent and trusted external evaluator |
| [Repair Loop](repair/) | [Campaigns](analysis/repair.csv) | Real lookup implementation, generated departure boards |
| [Packing](packing/) | [Campaigns](analysis/packing.csv) | Expression trees over online bin priority, [pilot](packing-pilot/) and [deployment check](analysis/packing-deployment.json) |
| [Routing](routing/) | [Campaigns](analysis/routing.csv) | Generated points and checked closed tours |
| [Crossing curves](simulator/) | [Campaigns](analysis/simulator.csv) | Analytic simulation only |
| [Recorded decision changes](readout/choices.json) | [Additional finalists](readout/freeze.json) | 144 frozen development prefixes and six reranked fixed searches |
| [One-decision interventions](interventions/) | [Outcomes](interventions/outcomes.json) | 768 positions in 64 simulated blocks with prior labels intact, hidden or permuted |
| [Unmodified upstream](karpathy.json) | Eligibility only | Locked CUDA wheel unavailable on the measurement host |

The [repeatability diagnostic](reproduction/comparison.json) compares one changed fresh launch with two updated runs. The [investigation](../docs/repeatability.md) separates variability in proposal selection from independently repeating the frozen candidate. These later launches do not count toward the registered panel totals.

For a complete positive example, see the [independent dispatch replay](rechecks/dispatch/r000-arx/readback.json) and [adapter receipt](connections.json). The recheck files contain fresh measurements. The adapter receipt shows the separate verdict check and trace import.

The dashboard can read any campaign panel. For example, from the repository root run

```sh
python3 -m arx export evidence/dispatch --out runs/dispatch.html
python3 -m arx explain evidence/dispatch r000-arx
./reproduce check --study dispatch --tables
```

## Reading the numbers

- **Quality** is the mean of the selected recipe's two setting means. The selected recipe is the original on a failed gate. For the external lookup task higher accuracy is better. Lower scores are better for the other panels.
- **Raw gain** is the mean signed difference of the nominated candidate from the baseline. **Gain** is zero after rejection. The sign is chosen so that a positive number is beneficial.
- **Target time** is the active cost of the full decision when both selected means reach the fixed target. A blank cell is a censored miss. A promotion need not meet the absolute target.
- **Harmful transfer** means an original-setting mean gain above zero and a shifted mean gain below zero. The denominator is the number of positive original-setting gains. Transferring a recipe and reusing past search evidence are separate comparisons.
- **Time** includes training, score computation, model inference, selection and worker overhead. Each row carries a share of the calibration work a single method would require. For the cost of the actual joint study use `observed_active_s` in its analysis file. Adding all standalone charges counts the shared bank multiple times. Nothing was billed by a model or hardware provider.
- The `resources` section compares exact work counts. Its common-deadline sensitivity counts a pending decision as zero improvement until the recorded finish. It simulates a fixed reservation. Real wall times are reported separately.

[Study design](../docs/protocol.md) · [Retrieval decisions](../docs/readout.md) · [Decision interventions](../docs/decision-study.md) · [Reproduction](../docs/reproduction.md)
