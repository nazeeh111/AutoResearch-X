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
from arx.metrics import COSTS  # noqa: E402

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
    if d.get("lo") is None:
        return f"{d['mean']:.{digits}f}"
    return f"{d['mean']:.{digits}f} [{d['lo']:.{digits}f}, {d['hi']:.{digits}f}]"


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


def readout_table(lines, result):
    lines.extend(
        [
            "## Using retrieval only to choose the finalist",
            "",
            f"The [one-step diagnostic](../docs/readout.md) kept all six fixed searches exactly as run. Retrieval changed {result['different']} finalists. Each alternative received a new set of 20 confirmations. This diagnostic adds {result['additional_worker_and_selection_s']:.2f} seconds of confirmation and selection plus {result['ablation_audit_s']:.2f} seconds of offline analysis. Both are outside the principal study costs.",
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
        "[Full method costs](costs.csv) · [Campaign files](README.md) · [Study design](../docs/protocol.md) · [Cost assumptions](../docs/costs.md)",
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
        data["followup"] = read(E / "analysis/followup.json")
    for key, d in data.items():
        if key == "followup":
            from complete_blocks import balanced

            shared = balanced(data["bytes"], read(E / "bytes/study.json"))
            extra["analysis/complete-blocks.json"] = (encode(shared) + "\n").encode()
            complete_table(lines, shared)
            readout_table(lines, read(E / "analysis/readout.json"))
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
