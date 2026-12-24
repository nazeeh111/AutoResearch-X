"""Read-only, dependency-free progress on a local console, over SSH or in a log."""

from __future__ import annotations

import shlex
import sys
import time

from .common import check, decode
from .dashboard import Snapshot
from .storage import notice, remaining_space


def printable(text):
    # Never interpret an operator's hypothesis or Git context as terminal control.
    return "".join(c if c.isprintable() else " " for c in str(text))


def trial_lines(row, nomination):
    cost = row["cost"]
    tokens = (
        f"{row['tokens']:,}"
        if not (row.get("error_type") and cost["calls"] and not row["tokens"])
        else "unknown"
    )
    samples = (
        f"{row['samples']:,}"
        if not (row.get("error_type") and cost["training_s"] and not row["samples"])
        else "unknown"
    )
    lines = [
        f"Trial {row['id']}    {row.get('action', row['phase'])}    "
        f"parent {row.get('parent') or '-'}    seed {row.get('seed', '-')}",
        f"  {cost['wall_s']:.2f}s charged    training {cost['training_s']:.2f}s    "
        f"scoring {cost['evaluation_s']:.2f}s    inference {cost['inference_s']:.2f}s",
        f"  selection {cost['memory_s']:.3f}s    overhead {cost['overhead_s']:.2f}s    "
        f"{tokens} proposal tokens    {samples} training tokens",
    ]
    if row.get("error_type"):
        lines.append("  Stopped    " + row["error_type"])
    if row.get("score") is not None:
        lines.append(f"  {row.get('split', 'dev')} score    {row['score']:.6f}")
    if row.get("curve"):
        lines.append("  Curve by step    " + "   ".join(f"{u} {v:.5f}" for u, v in row["curve"]))
    if row.get("checkpoint"):
        lines.append("  Checkpoint    " + row["checkpoint"])
    # A held-out baseline job has no edit. Link only a candidate to the frozen diff.
    change = nomination if row["phase"] == "confirm" and row["id"].endswith("-candidate") else row
    if change and change.get("hypothesis"):
        lines.extend(("", "Hypothesis " + change["id"], "  " + change["hypothesis"]))
    if change and change.get("patch"):
        lines.append("")
        lines.extend(change["patch"].rstrip("\n").split("\n"))
    return lines


def exchange_status(data, campaign, job, study, space):
    """Several finalists share a single set of baseline measurements."""
    arm = data["campaigns"][0]
    plan = data["plan"]
    p = plan["protocol"]
    jobs = arm["rows"]
    frozen = bool(data["freeze"])
    phase = "VERIFIED" if data["verified"] else "FROZEN" if frozen else "SEARCH"
    if any(r.get("error_type") for r in jobs):
        phase = "STOPPED"
    actual = sum(t["phase"] == "confirm" for t in jobs)
    expected = (len(arm["original"]) + 1) * p["seeds"] * 2
    paid = sum(
        (r["end"] - r["start"]) // p["quantum"]
        for r in jobs
        if "end" in r and not r.get("error_type")
    )
    at = f"{actual}/{expected} jobs" if frozen else "reserved"
    lines = [
        f"{plan['name']}    {phase}    {data['commit'][:12]}    {data['model']}",
        f"Search {arm['paid']} units    Confirmation {at}    "
        f"Work {paid}/{arm['units']} units    {arm['cost']['wall_s']:.1f}s charged",
        "Freeze " + (data["freeze"] or "pending"),
    ]
    if space:
        lines.append(notice(space))
    if arm["nominees"]:
        lines.append("")
        for i in arm["nominees"]:
            tag = (
                "backup"
                if i not in arm["original"]
                else "audit"
                if arm["audit"] == i
                else "nominee"
            )
            verdict = arm["outcomes"].get(str(i), {}).get("verdict", "pending")
            lines.append(f"T{i:<3}  {tag:8}  {verdict.upper()}")
    trial = str(arm["primary"]) if campaign in (None, arm["name"]) else campaign
    if campaign and campaign != arm["name"]:
        check(any(str(r.get("trial")) == trial for r in jobs), "unknown trial")
    if job or campaign:
        items = [r for r in jobs if (job == r["id"] if job else str(r.get("trial")) == trial)]
        check(not job or items, "job not recorded")
        if items:
            lines.append("")
            lines.extend(trial_lines(items[-1], None))
    if data["verified"] and trial in arm["outcomes"]:
        lines.append(
            f"\nInspect the paired decision with arx explain {shlex.quote(str(study))} {trial}"
        )
    return "\n".join(printable(s) for line in lines for s in line.split("\n"))


def present(data, campaign=None, job=None, *, study="STUDY", space=None):
    if "nominees" in data["campaigns"][0]:
        return exchange_status(data, campaign, job, study, space)
    check(not job or campaign, "choose a campaign for --job")
    plan = data["plan"]
    arms = data["campaigns"]
    sel = [r for r in arms if campaign is None or campaign == r["name"]]
    check(sel, "unknown campaign")
    prior = data["prior"]["wall_s"]
    charged = prior + sum(r["cost"]["wall_s"] for r in arms)
    search = plan["budget"]["search"] + 2
    confirm = plan["protocol"]["seeds"] * 4
    early = sum(t["phase"] == "search" for r in arms for t in r["rows"])
    late = sum(t["phase"] == "confirm" for r in arms for t in r["rows"])
    phase = "VERIFIED" if data["verified"] else "FROZEN" if data["freeze"] else "SEARCH"
    lines = [
        f"{plan['name']}    {phase}    {data['commit'][:12]}    {data['model']}",
        f"Pilot {len(data['history'])} jobs    Search {early}/{len(arms) * search}    "
        f"Confirmation {late}/{len(arms) * confirm}    {charged:.1f}s charged",
        "Freeze " + (data["freeze"] or "pending"),
        *([notice(space)] if space else []),
        "",
        f"{'Campaign':<20}  Search  Tests*  Choice   Seconds  Result",
    ]
    for r in sel:
        dev = sum(t["phase"] == "search" for t in r["rows"])
        long = len(r["rows"]) - dev
        bad = any("error_type" in t for t in r["rows"])
        if r["decision"]:
            result = r["decision"]["verdict"].upper() + (" (failed)" if bad else "")
        elif bad:
            result = "stopped"
        elif long:
            result = "awaiting replay" if long == confirm else "confirming"
        elif r["seal"]:
            result = "frozen"
        else:
            result = "searching" if dev else "waiting"
        lines.append(
            f"{r['name']:<20}  {dev:>2}/{search:<3}  {long:>2}/{confirm:<3}  "
            f"{r['candidate'] or '-':<6}  {r['cost']['wall_s']:>7.1f}  {result}"
        )
    lines.extend(
        (
            "",
            f"* Counts include failed jobs. Denominators are planned capacities. Ledger seconds include {prior:.1f}s of pilot work once in the total.",
        )
    )
    if campaign:
        arm = sel[0]
        rows = {r["id"]: r for r in arm["rows"]}
        check(not job or job in rows, "job not recorded for this campaign")
        if rows:
            row = rows[job] if job else arm["rows"][-1]
            lines.append("")
            lines.extend(trial_lines(row, rows.get(arm["candidate"])))
        if arm["decision"]:
            lines.append(
                f"\nInspect the full paired decision with arx explain {shlex.quote(str(study))} {campaign}"
            )
    return "\n".join(printable(x) for line in lines for x in line.split("\n"))


def updates(root, campaign=None, job=None, *, follow=False, interval=5):
    """Emit on committed changes and when available disk crosses the checkpoint estimate."""
    check(1 <= interval <= 3600, "refresh interval must be 1 to 3600 seconds")
    snapshot = Snapshot(root)
    last = None
    was_low = False
    while True:
        tag, raw, _ = snapshot.current()
        if tag != last:
            data = decode(raw)
        space = remaining_space(data, root)
        low = bool(space and space["below_estimate"])
        if tag != last or low != was_low:
            yield present(data, campaign, job, study=root, space=space)
            if (
                data["verified"]
                or not follow
                or any(
                    arm.get("nominees") is not None
                    and any(r.get("error_type") for r in arm["rows"])
                    for arm in data["campaigns"]
                )
            ):
                return
            last, was_low = tag, low
        time.sleep(interval)


def console(args):
    redraw = args.follow and sys.stdout.isatty()
    try:
        for frame in updates(
            args.study, args.campaign, args.job, follow=args.follow, interval=args.interval
        ):
            print(("\x1b[H\x1b[2J" if redraw else "") + frame, flush=True)
    except KeyboardInterrupt:
        pass
