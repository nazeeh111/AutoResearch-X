"""Typeset numerical results directly from public, machine-readable records."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import check, read  # noqa: E402

E = ROOT / "evidence"
PAPER = ROOT / "paper"
METHOD = {
    "greedy": "Greedy",
    "tpe": "Parzen",
    "openevolve": "Archive",
    "fixed": "Fixed",
    "memory": "Recall",
    "schedule": "Schedule",
    "arx": "Joint",
}
OTHER = {
    "dispatch": "Dispatch",
    "repair": "Lookup",
    "routing": "Routing",
    "packing": "Packing",
    "compression": "Compression",
    "simulator": "Simulation",
}
ORDER = {
    "prior": "Prior alone",
    "short": "Short",
    "corrected": "Prior with residual",
    "replicate": "Replicate",
    "extend": "Extend",
    "long": "Long reference",
}
ACTIONS = {
    "explore": "Explore",
    "branch": "Branch",
    "extend": "Extend",
    "replicate": "Replicate",
    "all": "All positions",
    "stop": "Stop vs. preserve",
    "vs_permuted": "Recall vs. permuted",
}
DASH = r"\textemdash"


def fmt(value, n=4, signed=False):
    if value is None:
        return DASH
    x = f"{value:+.{n}f}" if signed else f"{value:.{n}f}"
    if float(x) == 0:
        x = f"{0:.{n}f}"
    return f"${x}$"


def interval(result, d=4):
    if not result or result["lo"] is None:
        return DASH
    left, right = (fmt(result[k], d).strip("$") for k in ("lo", "hi"))
    return f"$[{left},{right}]$"


def row(*fields):
    return " & ".join(str(x) for x in fields) + r" \\"


def cmd(name, body):
    if isinstance(body, list):
        body = "\n".join(body)
    return r"\newcommand{\%s}{%%" % name + "\n" + body + "%\n}\n"


def analysis(panel):
    return read(E / "analysis" / (panel + ".json"))


def primary(data):
    reserved = analysis("reservations")["100"]["methods"] if data else {}
    tables = {k: [] for k in ("PrimaryRows", "CostRows", "DeadlineRows", "ContrastRows")}
    for key, name in METHOD.items():
        x = data["methods"][key] if data else None
        if x:
            tables["PrimaryRows"].append(
                row(
                    name,
                    x["complete"],
                    x["promotions"],
                    x["hit_target"],
                    fmt(x["quality"]["mean"]),
                    fmt(x["raw_gain"]["mean"], signed=True),
                    fmt(x["gain"]["mean"]),
                    f"{x['harmful']} / {x['positive_source']}",
                )
            )
            costs = x["cost"]
            tables["CostRows"].append(
                row(
                    name,
                    *(
                        fmt(costs[k + "_s"], 2 if k == "memory" else 1)
                        for k in (
                            "training",
                            "evaluation",
                            "inference",
                            "memory",
                            "overhead",
                            "wall",
                        )
                    ),
                )
            )
            times = data["resources"]["by_method"][key]["common_deadlines"]
            hits = fmt(x["target_time_if_hit"]["mean"], 1) + f" ({x['hit_target']}/6)"
            tables["DeadlineRows"].append(
                row(
                    name,
                    hits,
                    fmt(reserved[key]["capped_wait_s"]["mean"], 1),
                    *(fmt(times[k]["mean_deployed_gain"]) for k in ("25", "50", "75", "100")),
                )
            )
        else:
            for k, n in (("PrimaryRows", 7), ("CostRows", 6), ("DeadlineRows", 6)):
                tables[k].append(row(name, *[DASH] * n))
    for k in (
        "arx-schedule",
        "memory-fixed",
        "arx-memory",
        "schedule-fixed",
        "arx-greedy",
        "arx-tpe",
        "arx-openevolve",
    ):
        a, b = k.split("-")
        title = METHOD[a] + r" $-$ " + METHOD[b]
        if data:
            z = data["effects"][k]
            gain = z["gain"]
            tables["ContrastRows"].append(
                row(
                    title,
                    gain["n"],
                    fmt(gain["mean"], signed=True),
                    interval(gain),
                    f"{z['better']} / {z['worse']}",
                    z["nominations_changed"],
                )
            )
        else:
            tables["ContrastRows"].append(row(title, *[DASH] * 5))
    result = "".join(cmd(k, v) for k, v in tables.items())
    if data:
        for key, name in (("baseline_order", "BaselineReversals"), ("pair_order", "PairReversals")):
            flips, n = data[key]["flips"], data[key]["pairs"]
            value = f"{flips:,} reversals in {n:,} informative pairs"
            if n:
                value += rf" ({100 * flips / n:.1f}\%)"
            result += cmd(name, value)
        n = data["beneficial_source"]
        value = (
            (
                f"Of {n} positive original nominations, {data['harmful_transfer']} "
                "had a negative shifted gain."
            )
            if n
            else "No original nomination had positive mean gain."
        )
        result += cmd("TransferCount", value)
    else:
        for name in ("BaselineReversals", "PairReversals", "TransferCount"):
            result += cmd(name, "pending")
    return result


def scale(vals):
    lo, hi = min(0, min(vals)), max(0, max(vals))
    span = hi - lo or 0.1
    radius = 10 ** math.floor(math.log10(span / 4))
    step = next(radius * i for i in (1, 2, 2.5, 5, 10) if radius * i >= span / 4)
    ticks = range(math.floor((lo - 0.04 * span) / step), math.ceil((hi + 0.04 * span) / step) + 1)
    return [i * step for i in ticks]


def scatter(data):
    points = [
        (r["final_gain"], r["transfer_gain"], r["verdict"] == "promote")
        for r in data.get("campaigns", [])
        if "final_gain" in r
    ]
    src = [r"\setlength{\unitlength}{1pt}\begin{picture}(436,164)"]

    def put(x, y, what):
        src.append(rf"\put({x:.2f},{y:.2f}){{{what}}}")

    def label(x, y, text, anchor="c"):
        put(x, y, r"\makebox(0,0)[" + anchor + r"]{\footnotesize " + text + "}")

    if not points:
        label(218, 82, "No completed observations")
        return "\n".join(src + [r"\end{picture}"]) + "\n"
    xs, ys = scale([p[0] for p in points]), scale([p[1] for p in points])

    def px(v):
        return 51 + 246 * (v - xs[0]) / (xs[-1] - xs[0])

    def py(v):
        return 33 + 122 * (v - ys[0]) / (ys[-1] - ys[0])

    def rule(x, y, w, h, shade):
        put(x, y, rf"{{\color[gray]{{{shade}}}\rule{{{w:.2f}pt}}{{{h:.2f}pt}}}}")

    rule(px(0), 33, 297 - px(0), py(0) - 33, 0.93)
    for v in xs:
        rule(px(v), 33, 0.4, 122, 0.37 if not v else 0.82)
        label(px(v), 23, f"${v:.2f}$")
    for v in ys:
        rule(51, py(v), 246, 0.4, 0.37 if not v else 0.82)
        label(46, py(v), f"${v:.2f}$", "r")
    for x, y, accepted in sorted(points, key=lambda p: p[2]):
        put(
            px(x),
            py(y),
            r"\makebox(0,0){\color{ink}$\bullet$}"
            if accepted
            else r"\makebox(0,0){\color{muted}$\circ$}",
        )
    put(7, 94, r"\makebox(0,0){\rotatebox{90}{\footnotesize Shifted gain (bpb)}}")
    label(174, 6, "Original gain (bpb)")
    ok = sum(p[2] for p in points)
    put(322, 120, r"\makebox(0,0){\color{ink}$\bullet$}")
    label(331, 120, f"Promote ({ok})", "l")
    put(322, 102, r"\makebox(0,0){\color{muted}$\circ$}")
    label(331, 102, f"Retain ({len(points) - ok})", "l")
    rule(318, 79, 8, 8, 0.90)
    label(331, 83, "Harmful transfer", "l")
    return "\n".join(src + [r"\end{picture}"]) + "\n"


def sensitivity(preview):
    common = analysis("complete-blocks") if not preview else None
    extra = analysis("followup") if not preview else None
    rows = []
    for k, title in METHOD.items():
        if preview:
            rows.append(row(title, *[DASH] * 8))
            continue
        a, b = common["methods"][k], extra["methods"][k]
        rows.append(
            row(
                title,
                fmt(a["quality"]["mean"]),
                fmt(a["gain"]["mean"]),
                a["promotions"],
                a["hit_target"],
                fmt(b["quality"]["mean"]),
                fmt(b["gain"]["mean"]),
                b["promotions"] if b["complete"] else DASH,
                b["hit_target"] if b["complete"] else DASH,
            )
        )
    contrasts = []
    for group, title in (
        (None, "Seven complete"),
        ("four_complete", "Four complete"),
        ("scheduled", "All scheduled"),
    ):
        source = None if preview else (common if group is None else common["factorial"][group])
        values = []
        for k in ("recall", "schedule", "interaction"):
            if source:
                estimate = source["effects"][k]["gain"]
                values.append(fmt(estimate["mean"], 4, True))
                values.append(interval(estimate))
            else:
                values.extend((DASH, DASH))
        contrasts.append(row(title, len(source["blocks"]) if source else DASH, *values[::2]))
        contrasts.append(row("", "", *values[1::2]))
    return (
        cmd("SensitivityRows", rows)
        + cmd("FactorRows", contrasts)
        + cmd("CompleteCount", str(len(common["blocks"])) if common else r"\cdot")
    )


def selection(preview):
    paths = read(E / "readout/choices.json")["controls"]
    refined = analysis("actions")["report"]["measured"]["controls"] if not preview else None
    rows = []
    for k, policy in (("schedule", "Adaptive"), ("fixed", "Fixed")):
        for action in ("explore", "branch", "extend", "replicate"):
            r = paths[k]["by_control_action"][action]
            if not r["positions"]:
                continue
            extra = total = DASH
            if refined:
                updated = refined[k]["by_control_action"][action]
                extra = updated["additional_proven_changes"]
                total = r["changed_moves_bounds"][0] + extra
                check([total, total] == updated["changed_moves_bounds"], "uncertain move count")
            rows.append(
                row(
                    policy,
                    action.capitalize(),
                    r["positions"],
                    r["identified_moves"],
                    r["changed_moves_bounds"][0],
                    extra,
                    total,
                    r["changed_stops"],
                )
            )
    out = cmd("SwitchRows", rows)
    records = {} if preview else analysis("readout")["arms"]
    rows = []
    for i, (k, values) in enumerate(sorted(paths["fixed"]["reranked_only"].items()), 1):
        v = records.get(k)
        cells = (
            [
                fmt(v["fixed"]["quality"]),
                fmt(v["reranked"]["quality"]),
                fmt(v["raw_gain_change"], 4, True),
                fmt(v["retained_gain_change"], 4, True),
            ]
            if v and not v.get("incomplete")
            else [DASH] * 4
        )
        rows.append(row(i, values["observed"], values["reranked"], *cells))
    return out + cmd("RerankRows", rows)


def recovery(preview):
    cases = read(E / "outage/freeze.json")["campaigns"]
    outcomes = {} if preview else read(E / "outage/summary.json")
    totals = {} if preview else analysis("accounting")["totals"]
    rows = []
    for label, case in sorted(cases.items()):
        title = METHOD[label.split("-")[1]] if case["original_panel"] == "bytes" else "Reranked"
        result = outcomes.get("arms", {}).get(label, {})
        fields = [DASH] * 3
        if result.get("complete"):
            fields = [
                fmt(result["raw_gain"], 4, True),
                fmt(result["minimum_gain"], 4, True),
                "Yes" if result["clears_margin"] else "No",
            ]
        rows.append(row(title, case["block"] + 1, case["successful_roles"], *fields))
    out = cmd("StorageRows", rows)
    if preview:
        return out + cmd("StorageOutcome", "Pending.") + cmd("AuditCosts", "Pending.")
    out += cmd(
        "StorageOutcome",
        f"The repeats took {outcomes['additional_s']:,.1f} additional seconds. "
        f"Of {outcomes['matched_roles']} earlier scores with a direct match, "
        f"{outcomes['exact_scores']} repeated exactly.",
    )
    out += cmd(
        "AuditCosts",
        (
            f"Across the timed studies and checks, gross recorded time was {totals['ledger_s'] / 3600:.2f} hours. "
            f"Subtracting {totals['recovered_overhead_s'] / 3600:.2f} hours of recovery overhead gives an "
            f"active estimate of {totals['estimated_active_s'] / 3600:.2f} hours. "
            f"Phase timers recorded {totals['training_s'] / 3600:.2f} hours training, "
            f"{totals['evaluation_s'] / 3600:.2f} evaluating, "
            f"{totals['inference_s'] / 3600:.2f} proposing and "
            f"{totals['selection_s']:.1f} seconds choosing and scheduling. "
            f"The largest recorded worker peak was {totals['max_recorded_worker_peak_bytes'] / 2**20:,.1f} MiB."
        ),
    )
    return out


def replication(preview):
    panels = {
        "bytes": "Byte model",
        "followup": "Additional block",
        "readout": "Reranking",
        "outage": "Recovery",
        "novel": "Cross-corpus",
        "rtl": "Lookup tables",
    }
    audits = []
    for name, title in panels.items():
        if preview and not (E / f"reference/{name}.json").exists():
            audits.append(row(title, *[DASH] * 5))
            continue
        weights = read(E / f"weights/{name}.json")
        verification = read(E / f"reference/{name}.json")
        summary = verification["summary"]
        check(verification["identity"]["archive"] == weights["archive_sha256"], "different state")
        check(summary["scored"] == weights["jobs"], "different scoring count")
        mantissa, exponent = f"{summary['maximum_error']:.2e}".split("e")
        audits.append(
            row(
                title,
                weights["distinct_files"],
                summary["scored"],
                summary["decisions"],
                rf"${mantissa}\times 10^{{{int(exponent)}}}$",
                fmt(verification["audit_s"], 1),
            )
        )
    pairs = []
    if preview:
        pairs = [row(i + 1, *[DASH] * 6) for i in range(5)]
    else:
        record = read(E / "bytes/traces/r000-arx.json")
        obs = {v["id"]: v for v in record["rows"]}
        check(
            obs["s012"]["parent"] == "s007"
            and obs["s012"]["end"] == 64
            and obs["final-00-candidate"]["seed"] == 59511588
            and obs["final-00-candidate"]["checkpoint"].startswith("2623b7fc"),
            "different worked example",
        )
        for i in range(5):
            values = []
            for split in ("final", "transfer"):
                b, c = (obs[f"{split}-{i:02d}-{role}"] for role in ("baseline", "candidate"))
                check(b["seed"] == c["seed"] and b["start"] == c["start"] == 0, "unpaired")
                check(b["end"] == c["end"] == 192, "wrong horizon")
                values.extend((fmt(b["score"]), fmt(c["score"]), fmt(b["score"] - c["score"])))
            pairs.append(row(i + 1, *values))
    return cmd("CheckRows", audits) + cmd("WorkedRows", pairs)


def numbers(preview):
    data = analysis("bytes") if not preview else {}
    out = (
        primary(data)
        + sensitivity(preview)
        + selection(preview)
        + recovery(preview)
        + replication(preview)
    )
    other = []
    for key, name in OTHER.items():
        d = (
            analysis(key)["methods"]
            if not preview or (E / "analysis" / (key + ".json")).exists()
            else {}
        )
        other.append(
            row(name, *(fmt(d[m]["quality"]["mean"], 3) if m in d else DASH for m in METHOD))
        )
    out += cmd("OtherRows", other)
    a = read(E / "interventions/outcomes.json")["summary"]["by_action"]
    rows = []
    split = analysis("actions")["report"]["simulated"] if not preview else None
    for k, title in ACTIONS.items():
        if k in ("all", "stop"):
            rows.append(r"\midrule")
        rows.append(
            row(
                title,
                a[k]["positions"],
                split[k]["next_move"] if split else DASH,
                split[k]["stop_only"] if split else DASH,
                a[k]["nominations_changed"],
                a[k]["deployed_better"],
                a[k]["deployed_worse"],
            )
        )
    out += cmd("ActionRows", rows)
    ci = a["all"]["raw_block_means"]
    out += cmd(
        "InterventionEffect",
        fmt(ci["mean"], 5, True) + r" with a 95\% block interval " + interval(ci, 5),
    )
    rankings = read(E / "horizons/outcomes.json") if not preview else {}
    sources = read(E / "novel/summary.json")["settings"] if not preview else {}
    order = []
    for (key, title), u in zip(ORDER.items(), ("0", "32", "32", "64", "64", "192"), strict=True):
        order.append(
            row(
                title,
                u,
                *(
                    fmt(rankings[split]["accuracy"][key]["mean"], 3) if rankings else DASH
                    for split in ("final", "transfer")
                ),
            )
        )
    out += cmd("OrderingRows", order)
    novel = []
    for k, name in {"baseline": "Baseline", **METHOD}.items():
        if k not in sources:
            novel.append(row(name, *[DASH] * 4))
        elif k == "baseline":
            novel.append(row(name, fmt(sources[k]["mean"]), DASH, DASH, DASH))
        else:
            r = sources[k]
            novel.append(
                row(
                    name,
                    fmt(r["mean"]),
                    fmt(r["mean_gain"], signed=True),
                    fmt(min(r["gains"]), signed=True),
                    "Yes" if r["pass"] else "No",
                )
            )
    out += cmd("NovelRows", novel)
    return {"measurements.tex": out, "scatter.tex": scatter(data)}


def render(preview=None, verify=False):
    dest = preview or PAPER
    if preview:
        dest.mkdir(parents=True, exist_ok=False)
        for name in ("main.tex", "references.tex"):
            shutil.copyfile(PAPER / name, dest / name)
        names = (
            "AbstractResult",
            "PrimarySummary",
            "PolicyResult",
            "SelectionResult",
            "SensitivityResult",
            "OrderingResult",
            "WorkParity",
            "CostResult",
            "NovelResult",
            "RtlResult",
            "OtherResult",
            "ColdResult",
            "ConclusionText",
        )
        (dest / "interpretation.tex").write_text(
            "".join(cmd(k, "Development layout only. Final evaluation is pending.") for k in names)
        )
    for name, content in numbers(bool(preview)).items():
        if verify:
            check((dest / name).read_text() == content, "report differs from evidence: " + name)
        else:
            (dest / name).write_text(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--preview", type=Path, help="typeset the layout with missing cells explicitly marked"
    )
    mode.add_argument("--verify", action="store_true")
    a = parser.parse_args()
    render(a.preview, a.verify)
