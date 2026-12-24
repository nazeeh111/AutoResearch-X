"""Human-readable view of a verified campaign, suitable for a terminal or a plain log."""

import shlex
from pathlib import Path

from .audit import trace
from .common import check, digest, read
from .ledger import Ledger
from .metrics import recovery_overhead, spend


def explain_exchange(root, name):
    from .campaign import replay_exchange
    from .progress import printable

    report = replay_exchange(root)
    check("outcomes" in report, "no completed confirmation")
    choice = report["selected"]
    if name == "r000-exchange":
        name = str(choice if choice >= 0 else report["queue"]["started"][0])
    check(name in report["outcomes"], "no such confirmed trial")
    result = report["outcomes"][name]
    header = read(root / "exchange.json")
    freeze = read(root / "freeze.json")
    i = int(name)
    prompt = header["proposals"][i]["hypothesis"]
    lines = [
        f"T{name}    {result['verdict'].upper()}    {prompt}",
        f"Frozen position {freeze['priority'].index(i) + 1}    {report['freeze']}",
        f"Every gain must exceed {header['plan']['objective']['margin']}",
        "",
        "Setting           Seed      Baseline    Candidate         Gain",
    ]
    from .contract import gain

    a = read(root / "traces/confirm--1.json")["rows"]
    b = read(root / "traces" / f"confirm-{name}.json")["rows"]
    base = {(r["split"], r["seed"]): r["score"] for r in a}
    rejected = False
    for row in b:
        split, seed = row["split"], row["seed"]
        original = base[split, seed]
        value = row["score"]
        change = gain(header["plan"], original, value)
        note = "  diagnostic" if rejected and header["reclaim"] else ""
        if not rejected and change <= header["plan"]["objective"]["margin"]:
            rejected = True
            note = "  disqualified"
        lines.append(
            f"{split:<10}  {seed:>10}  {original:>12.6f} {value:>12.6f} {change:+12.6f}{note}"
        )
    if "failure" in result:
        lines.append("Missing pairs are unscored.")
    quality = "Baseline" if rejected else f"T{name}"
    selected = "baseline" if choice < 0 else f"T{choice}"
    lines.extend(
        [
            "",
            f"Campaign selection    {selected}    {report['units']:,} units    {report['wall_s']:.1f}s",
            f"{quality} mean    {result['selected_mean']:.6f}    target {'met' if result['target_met'] else 'missed'}",
            f"Job trace    arx replay {shlex.quote(str(root))} --trace {name}",
        ]
    )
    return "\n".join(map(printable, lines))


def explain(directory, name):
    root = Path(directory)
    if (root / "exchange.json").is_file():
        return explain_exchange(root, str(name))
    proof = trace(root, name)
    h = read(root / "study.json")
    plan = h["plan"]
    outcome = proof["decision"]
    log = Ledger(root, name, digest(h))
    cutoff = plan["objective"]["margin"]
    prog = plan["protocol"]
    prior = Ledger(root, "history", digest(h))
    burden = (prior.spent + read(root / "calibration.json")["seconds"]) / h["repeats"]
    long = prog["quantum"] * prog["long"]
    metric = plan["objective"]["metric"]
    total = spend(log.rows)
    uncertain = recovery_overhead(log.rows) + recovery_overhead(prior.rows) / h["repeats"]
    clock = "Ledger time" if uncertain else "Active time"
    lines = [
        f"{plan['name']}   /   {name}",
        "",
        f"Decision     {outcome['verdict'].upper()}",
        f"Revision     {proof['input_commit'][:12]}",
        f"Freeze       {proof['freeze_sha256'][:12]}",
        f"Nomination   {proof['candidate'] or 'none'}",
        f"{clock}  {log.spent + burden:.2f}s including {burden:.2f}s of prior work",
        f"Model        {int(total['calls'])} calls, {total['model_tokens']:,} tokens",
    ]
    if uncertain:
        lines.append(f"Recovery     {uncertain:.2f}s of overhead includes an unobserved interval.")
    if "settings" in outcome:
        lines.extend(
            [
                "",
                f"{metric}   /   {prog['quantum']} short, {long} long   /   {prog['seeds']} seeds per setting",
                "",
                "Setting      Baseline  Candidate   Mean gain    Weakest",
            ]
        )
        for key in ("final", "transfer"):
            row = outcome["settings"][key]
            label = "Original" if key == "final" else "Shifted"
            lines.append(
                f"{label:<10} {row['baseline']:10.5f} {row['candidate']:10.5f} "
                f"{row['mean_gain']:+11.5f} {row['lower_median']:+10.5f}"
            )
        lines.extend(
            [
                "",
                f"Every paired gain must exceed {cutoff:g} in both settings.",
                f"Selected mean {outcome['selected_mean']:.5f}. Target {plan['objective']['target']:g} "
                f"{'met' if outcome['target_met'] else 'missed'}.",
            ]
        )
        first = next(r for r in proof["confirmation"] if r["id"] == "final-00-candidate")
        lines.extend(
            [
                "",
                f"Trace   {proof['candidate']} -> freeze -> {first['id']}  seed {first['seed']}",
                f"        start {first['start']}, end {first['end']}, score {first['score']:.6f}",
            ]
        )
        if first["checkpoint"]:
            lines.append(f"        checkpoint {first['checkpoint'][:20]}")
    else:
        lines.extend(["", "No verified gain. Incomplete evidence."])
        lines.extend(f"  {r['id']}  {r['error_type']}" for r in log.rows if "error" in r)
    return "\n".join(lines)
