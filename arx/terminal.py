"""Human-readable view of a verified campaign, suitable for a terminal or a plain log."""

from pathlib import Path

from .audit import trace
from .common import digest, read
from .ledger import Ledger
from .metrics import recovery_overhead, spend


def explain(directory, name):
    root = Path(directory)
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
