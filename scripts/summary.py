"""Publish human-readable panel estimates, intervals and a rectangular cost table."""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, encode, read  # noqa: E402
from arx.contract import POLICIES  # noqa: E402
from arx.metrics import COSTS, interval  # noqa: E402
from arx.pricing import scenario  # noqa: E402

E = ROOT / "evidence"
TITLES = {
    "bytes": "Byte decoder",
    "rtl": "Generated trace to RTL",
    "packing": "Online packing",
    "dispatch": "Shop dispatch",
    "repair": "Departure lookup",
    "routing": "Courier routes",
    "compression": "Text compression",
    "simulator": "Crossing curves, simulation",
}
CONTRASTS = (
    "arx-schedule",
    "memory-fixed",
    "arx-memory",
    "schedule-fixed",
    "arx-greedy",
    "arx-tpe",
    "arx-openevolve",
)
LABELS = {
    "arx": "Joint",
    "schedule": "Schedule",
    "memory": "Recall",
    "fixed": "Fixed",
    "greedy": "Greedy",
    "tpe": "Parzen",
    "openevolve": "Archive",
}
EXTRA_COSTS = ("model_tokens", "train_tokens", "peak_worker_bytes", "peak_vram_bytes")


def estimate(d, digits=4):
    if d.get("mean") is None:
        return "—"

    def show(v):
        field = f"{v:.{digits}f}"
        return field.lstrip("-") if float(field) == 0 else field

    if d.get("lo") is None:
        return show(d["mean"])
    return f"{show(d['mean'])} [{show(d['lo'])}, {show(d['hi'])}]"


def reservations(plan, data):
    """Charge the same slot even on failure, isolating the availability of a result."""
    import math

    if __package__:
        from .complete_blocks import FACTORS
    else:
        from complete_blocks import FACTORS

    arms = {}
    for row in data["campaigns"]:
        group = arms.setdefault(row["block"], {})
        check(row["method"] not in group, "repeated row in matched block")
        group[row["method"]] = row
    result = {}
    for pct in (25, 50, 75, 100):
        limit = plan["budget"]["seconds"] * pct / 100
        slot = scenario(plan, data, seconds=limit, hourly_usd=1.0, proposal_usd=0.0)
        for method, m in slot["methods"].items():
            earlier = data["resources"]["by_method"][method]["common_deadlines"][str(pct)]
            check(
                m["hits"] == earlier["target_hits"]
                and m["verified"] == earlier["decisions"]
                and math.isclose(
                    m["deployed_gain"]["mean"], earlier["mean_deployed_gain"], abs_tol=1e-12
                ),
                "different common deadline results",
            )
        slot["factorial_gain"] = {}
        for key, weights in FACTORS.items():
            gains = []
            for block in arms.values():
                check(set(weights) <= set(block), "unscheduled factor")
                gains.append(
                    math.fsum(
                        w * block[m]["gain"]
                        for m, w in weights.items()
                        if "quality" in block[m] and block[m]["cost"]["wall_s"] <= limit
                    )
                )
            estimate_at_deadline = interval(gains)
            check(
                math.isclose(
                    estimate_at_deadline["mean"],
                    math.fsum(
                        w * slot["methods"][m]["deployed_gain"]["mean"] for m, w in weights.items()
                    ),
                    abs_tol=1e-12,
                ),
                "factor contrast differs from delivery means",
            )
            slot["factorial_gain"][key] = estimate_at_deadline
        result[str(pct)] = slot
    return result


def reservation_table(lines, booked):
    slot = booked["100"]
    lines.extend(
        [
            "## What was available by the deadline?",
            "",
            "All six primary blocks enter each estimate. A missed target, failure or late result consumes the full simulated 3,600 s slot. For a hit, capped wait uses measured completion time. The reserved price is hypothetical at $1 per hour with no fee per proposal. It charges idle time. The disposition of a job and the time recorded in its trace stay unchanged.",
            "",
            "| Policy | Deliveries | Hits | Mean capped wait (s) | Gain per simulated reserved dollar |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for key in POLICIES:
        v = slot["methods"][key]
        lines.append(
            "| "
            + " | ".join(
                [
                    LABELS[key],
                    f"{v['verified']}/{v['campaigns']}",
                    f"{v['hits']}/{v['campaigns']}",
                    estimate(v["capped_wait_s"], 1),
                    estimate(v["gain_per_reserved_usd"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "[Paired estimates at four equal deadlines](analysis/reservations.json) include changes in gain, capped wait and hit rate. All intervals condition on the same pilot bank. The six-block estimates measure delivery in the observed environment. The next table restricts the analysis to blocks with no missing outcome.",
            "",
        ]
    )

    lines.extend(
        [
            "### Policy changes at shorter deadlines",
            "",
            "The gain differences below use all six scheduled blocks. Each policy keeps its actual timing. This retrospective calculation varies only the point at which an unfinished decision is counted as zero improvement. Retrieval changes both proposal selection and potentially nomination. The estimates cannot isolate an individual step.",
            "",
            "| Seconds | Retrieval | Scheduling | Interaction |",
            "| ---: | ---: | ---: | ---: |",
        ]
    )
    for group in booked.values():
        stats = group["factorial_gain"]
        lines.append(
            "| "
            + " | ".join(
                [
                    f"{group['seconds']:,.0f}",
                    *(estimate(stats[k]) for k in ("recall", "schedule", "interaction")),
                ]
            )
            + " |"
        )
    lines.append("")


def complete_table(lines, result):
    blocks = ", ".join(str(b + 1) for b in result["blocks"]) or "none"
    lines.extend(
        [
            "## Primary byte study on fully observed blocks",
            "",
            f"All seven methods finished in blocks {blocks} (numbered from 1). This sensitivity analysis removes a whole block if any of its seven campaigns is missing. The scheduled analysis above retains every block. The calibration charge per campaign is unchanged. [Numerical results](analysis/complete-blocks.json)",
            "",
            "| Policy | Quality | Retained gain | Promoted | Hits | Mean seconds if hit | Mean capped wait |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for method in POLICIES:
        r = result["methods"][method]
        lines.append(
            "| "
            + " | ".join(
                [
                    LABELS[method],
                    estimate(r["quality"]),
                    estimate(r["gain"]),
                    f"{r['promotions']}/{r['complete']}",
                    f"{r['hit_target']}/{r['complete']}",
                    estimate(r["target_time_if_hit"], 1),
                    estimate(r["capped_wait_s"], 1),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            f"A miss contributes the full {result['deadline_s']:,} s reservation to capped wait. The two main effects average over the other factor. The interaction subtracts the recall effect at fixed scheduling from its effect under adaptive scheduling. These are paired descriptive estimates on the same complete blocks.",
            "",
            "| Contrast | Retained gain | Raw gain | Retained gain per active hour |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for key, label in (
        ("recall", "Retrieval"),
        ("schedule", "Scheduling"),
        ("interaction", "Interaction"),
        *((key, " minus ".join(LABELS[m] for m in key.split("-"))) for key in CONTRASTS),
    ):
        r = result["effects"][key]
        lines.append(
            "| "
            + " | ".join([label, *(estimate(r[k]) for k in ("gain", "raw_gain", "gain_per_hour"))])
            + " |"
        )
    lines.append("")


def factorial_table(lines, result):
    lines.extend(
        [
            "## How missing campaigns affect the two factors",
            "",
            "This additional sensitivity check was specified after seeing the outcomes. It compares Fixed, Recall, Schedule and Joint. The four-policy rows omit a block only if a required policy is missing. The scheduled rows charge a full reservation per policy. A decision unavailable by the deadline earns zero gain and no hit. Every miss incurs the entire wait. Gain is in bits per byte. Positive differences favor the change for gain and hit rate, negative differences favor it for waiting time.",
            "",
            "| Sample | Blocks | Change | Retained gain | Hit rate difference | Capped wait difference (s) |",
            "| --- | ---: | --- | ---: | ---: | ---: |",
        ]
    )
    for key, label in (("four_complete", "Four policies complete"), ("scheduled", "All scheduled")):
        group = result["factorial"][key]
        for factor, title in (
            ("recall", "Retrieval"),
            ("schedule", "Scheduling"),
            ("interaction", "Interaction"),
        ):
            effect = group["effects"][factor]
            fields = [
                label,
                str(len(group["blocks"])),
                title,
                estimate(effect["gain"]),
                estimate(effect["target_hit"], 3),
                estimate(effect["capped_wait_s"], 1),
            ]
            lines.append("| " + " | ".join(fields) + " |")
    lines.extend(
        [
            "",
            "The [within-block differences](analysis/complete-blocks.json) preserve the pairing. The proposal model, evaluation settings and pilot bank are shared. Excluding otherwise usable blocks because a comparator was missing changes the sample. None of these calculations fills in an unobserved score.",
            "",
        ]
    )


def readout_table(lines, result):
    lines.extend(
        [
            "## Using retrieval only to choose the finalist",
            "",
            f"The [one-step diagnostic](../docs/readout.md) kept all six fixed searches exactly as run. Retrieval changed {result['different']} finalists. Each alternative was allocated 20 additional jobs. This diagnostic adds an estimated {result['additional_active_s']:.2f} seconds of confirmation and selection plus {result['ablation_audit_s']:.2f} seconds of offline analysis. Its ledger also includes {result['recovered_overhead_s']:.2f} seconds of overhead during an outage. Both are outside the principal study costs.",
            "",
            "| Control | Original | With prior | Selected quality before | After | Change in raw gain | Change in retained gain |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for arm, v in result["arms"].items():
        cells = [f"[{arm}](readout/traces/{arm}.json)", v["observed"], v["alternative"]]
        if v.get("incomplete"):
            cells.extend(["—"] * 4)
        else:
            cells.extend(
                [
                    f"{v['fixed']['quality']:.4f}",
                    f"{v['reranked']['quality']:.4f}",
                    f"{v['raw_gain_change']:+.4f}",
                    f"{v['retained_gain_change']:+.4f}",
                ]
            )
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend(
        [
            "",
            f"Across {result['complete_pairs']} pairs of completed campaigns, the change in raw gain was {estimate(result['mean_raw_change'])}. For retained gain the change was {estimate(result['mean_retained_change'])}. Exact repetition held for {result['exact_scores']} of {result['repeated_roles']} common role scores. [Full diagnostic](analysis/readout.json)",
            "",
        ]
    )


def summary(names, *, supplemental=False):
    data = {k: read(E / "analysis" / (k + ".json")) for k in names}
    total = sum(len(d["campaigns"]) for d in data.values())
    complete = total - sum(d["failures"] for d in data.values())
    hours = (
        sum(d["including_prior_s"] - d.get("recovered_job_overhead_s", 0) for d in data.values())
        / 3600
    )
    usd = sum(
        sum(s["usd"] for s in d["resources"]["by_campaign"].values())
        + d["resources"]["history"]["usd"]
        for d in data.values()
    )
    check(usd == 0, "priced study requires paid accounting")
    lines = [
        "# Results by workload",
        "",
        f"{complete} of {total} scheduled campaigns completed. Across these panels, active job time plus one copy of each calibration bank totaled {hours:.3f} hours. This is a sum over jobs on a shared CPU host. Jobs can overlap. External charges were $0, so measured gain per dollar is undefined.",
        "",
        "[Method costs](costs.csv) · [One-time charges](accounting.csv) · [Campaign files](README.md) · [Study design](../docs/protocol.md) · [Cost assumptions](../docs/costs.md)",
        "",
        "Each block evaluates all policies selected for the panel. Joint uses both retrieval and adaptive scheduling. Recall uses retrieval on a fixed schedule. Schedule allocates trials without earlier pilot trajectories. Archive uses the OpenEvolve population library. Greedy applies keep-or-discard behavior to the same task. The [unchanged upstream baseline](karpathy.json) was ineligible and contributes no score.",
        "",
        "| Panel | Scheduled | Promoted | Target hits | Failed | Harmful / source positive | Active seconds |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, d in data.items():
        a = d["methods"].values()
        lines.append(
            f"| [{TITLES[key]}](analysis/{key}.csv) | {len(d['campaigns'])} | "
            f"{sum(m['promotions'] for m in a)} | {sum(m['hit_target'] for m in a)} | "
            f"{d['failures']} | {d['harmful_transfer']} / {d['beneficial_source']} | {d['including_prior_s'] - d.get('recovered_job_overhead_s', 0):.2f} |"
        )
    lines.extend(
        [
            "",
            "The totals cover the scheduled panels only. Active time omits recovered job overhead because it includes an unobserved interval. [The recovery note](../docs/followup.md) explains the separate charge retained in the CSV. Separate audits include the [single-decision simulation](interventions/runtime.json), [fresh-search repeatability check](reproduction/comparison.json), cross-corpus study and independent rechecks. A harmful transfer improves the original mean and worsens the shifted mean before the gate.",
            "",
            "## Reading the estimates",
            "",
            "- Quality averages the selected score over both settings. A rejection selects the baseline. Gains are signed so positive values favor an edit. Raw gain describes the attempted edit. Retained gain is zero after rejection.",
            "- Hit counts use every scheduled campaign as the denominator. Time to target includes only hits at the terminal decision. Non-hits are censored. Missing quality and time are marked with a dash.",
            "- Brackets give 95% percentile intervals resampling campaign blocks. An interval with very few observations has little precision. The contrast tables subtract the second policy from the first within block.",
            "- Each standalone method bears its amortized pilot cost. The joint totals above count each bank only once. The cost table gives per-campaign means of time components, tokens and process high-water measurements. A zero in a memory column can mean no reading was available. Documented training tokens include additional progress established by [unfinished checkpoints](partial-work/). No timing is added twice. Token counts omit any unobserved work.",
            "",
        ]
    )
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "panel",
            "method",
            "scheduled",
            "complete",
            "promoted",
            "hit_target",
            "mean_s_if_hit",
            *COSTS,
            *EXTRA_COSTS,
            "additional_partial_train_tokens",
            "documented_train_tokens",
        ]
    )
    extra = {}
    if supplemental:
        totals = read(E / "analysis/accounting.json")["totals"]
        lines.extend(
            [
                "### Cost of all timed work",
                "",
                f"The [cost inventory](accounting.csv) includes the scheduled studies above, extra training, the separate sensitivity block, recorded cold checks, failures, repeatability experiments and timed audits. These receipts total {totals['ledger_s'] / 3600:.3f} ledger hours. Removing {totals['recovered_overhead_s'] / 3600:.3f} hours of overhead on recovered jobs leaves an estimated {totals['estimated_active_s'] / 3600:.3f} hours of activity. This is summed job time on a shared CPU. [Scope and exclusions](../docs/costs.md#which-timers-enter-the-total) · [Totals](analysis/accounting.json)",
                "",
            ]
        )
        data["followup"] = read(E / "analysis/followup.json")
    for key, d in data.items():
        if key == "followup":
            if __package__:
                from .complete_blocks import balanced
            else:
                from complete_blocks import balanced

            shared = balanced(data["bytes"], read(E / "bytes/study.json"))
            extra["analysis/complete-blocks.json"] = (encode(shared) + "\n").encode()
            paid = reservations(read(E / "bytes/study.json")["plan"], data["bytes"])
            extra["analysis/reservations.json"] = (encode(paid) + "\n").encode()
            reservation_table(lines, paid)
            complete_table(lines, shared)
            factorial_table(lines, shared)
            readout_table(lines, read(E / "analysis/readout.json"))
            outage = read(E / "outage/summary.json")
            lines.extend(
                [
                    "## After the storage outage",
                    "",
                    f"One [separate diagnostic](../docs/storage.md) repeated the four interrupted paired tests from step zero. It took {outage['additional_s']:.2f} additional seconds. Of {outage['matched_roles']} jobs observed twice, {outage['exact_scores']} had exactly equal scores. These checks do not replace the original failures.",
                    "",
                    "| Original campaign | Experiment | Independent result | Weakest gain |",
                    "| --- | --- | --- | ---: |",
                ]
            )
            for name, r in outage["arms"].items():
                what = "Selection only" if name == "r005-fixed" else "Primary"
                outcome = (
                    ("Clears margin" if r["clears_margin"] else "Misses margin")
                    if r["complete"]
                    else "Incomplete"
                )
                weak = f"{r['minimum_gain']:+.5f}" if r["complete"] else "—"
                lines.append(
                    f"| [{name}](outage/traces/{name}.json) | {what} | {outcome} | {weak} |"
                )
            lines.append("")
            lines.extend(
                [
                    "## Separate seven-policy byte study",
                    "",
                    f"The [additional block](../docs/followup.md) used a different seed, a new development bank and the version 3 population adapter. It ran for {d['observed_active_s']:.2f} active seconds with {d['failures']} failures. Each policy bears the full calibration cost when considered on its own. This block is excluded from the totals above. One observation gives no between-block uncertainty estimate.",
                    "",
                ]
            )
        h = read(E / key / "study.json")
        objective = h["plan"]["objective"]
        suffix = "lower" if objective["direction"] == "min" else "higher"
        protocol = h["plan"]["protocol"]
        q = protocol["quantum"]
        lines.extend(
            [
                *(["## " + TITLES[key], ""] if key in TITLES else []),
                f"[Raw trials]({key}/traces/) · [Decisions]({key}/decisions.json) · [Estimates](analysis/{key}.json)",
                "",
                f"Metric in {objective['metric']}, {suffix} is better. The target is {objective['target']:g} in each setting and the strict gain margin is {objective['margin']:g}. A short trial uses {q} units. Each confirmation job uses {q * protocol['long']}, with {protocol['seeds']} pairs per setting.",
                "",
                "| Policy | Quality | Raw gain | Retained gain | Promoted | Target hits | Seconds if hit |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for method in POLICIES:
            if method not in d["methods"]:
                continue
            m = d["methods"][method]
            t = m["target_time_if_hit"]
            partial = (
                sum(
                    read(f)["completed_training_tokens"]
                    for f in (E / "partial-work" / key).glob(f"r*-{method}/progress.json")
                )
                / m["campaigns"]
            )
            cells = [
                LABELS[method],
                estimate(m["quality"]),
                estimate(m["raw_gain"]),
                estimate(m["gain"]),
                f"{m['promotions']}/{m['campaigns']}",
                f"{m['hit_target']}/{m['campaigns']}",
                estimate(t, 1),
            ]
            lines.append("| " + " | ".join(cells) + " |")
            writer.writerow(
                [
                    key,
                    method,
                    m["campaigns"],
                    m["complete"],
                    m["promotions"],
                    m["hit_target"],
                    t["mean"],
                    *[m["cost"][index] for index in (*COSTS, *EXTRA_COSTS)],
                    partial,
                    m["cost"]["train_tokens"] + partial,
                ]
            )
        if d["effects"]:
            lines.extend(
                [
                    "",
                    "| Contrast | Blocks | Change in retained gain | Better | Worse | Changed choice |",
                    "| --- | ---: | ---: | ---: | ---: | ---: |",
                ]
            )
            for contrast in CONTRASTS:
                if contrast not in d["effects"]:
                    continue
                v = d["effects"][contrast]
                title = " minus ".join(LABELS[k] for k in contrast.split("-"))
                lines.append(
                    f"| {title} | {v['gain']['n']} | {estimate(v['gain'])} | {v['better']} | "
                    f"{v['worse']} | {v['nominations_changed']} |"
                )
        for r in d["campaigns"]:
            if r["errors"]:
                lines.extend(
                    [
                        "",
                        f"Failure in [{r['campaign']}]({key}/traces/{r['campaign']}.json) with "
                        + ", ".join(r["errors"])
                        + ". The baseline remains selected.",
                    ]
                )
        if d["pair_order"]["pairs"]:
            x, y = d["baseline_order"], d["pair_order"]
            lines.extend(
                [
                    "",
                    f"The order reversed in {x['flips']} of {x['pairs']} non-tied comparisons against "
                    f"the baseline and {y['flips']} of {y['pairs']} comparisons between distinct nominations. "
                    f"There were {y['ties']} tied nomination comparisons. Endpoints use the first and last development readings of fresh runs.",
                ]
            )
        lines.append("")
    return {
        **extra,
        "results.md": ("\n".join(lines).rstrip() + "\n").encode(),
        "costs.csv": buf.getvalue().encode(),
    }


def generate(*, verify=False, preview=None):
    selected = [k for k in TITLES if not preview or (E / "analysis" / (k + ".json")).exists()]
    for name, raw in summary(
        selected,
        supplemental=not preview or (E / "analysis/followup.json").exists() and "bytes" in selected,
    ).items():
        target = (preview or E) / name
        if verify or target.exists():
            check(target.read_bytes() == raw, "aggregate results drift at " + name)
        else:
            atomic(target, raw)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    p.add_argument("--preview", type=Path)
    args = p.parse_args()
    generate(verify=args.verify, preview=args.preview)
