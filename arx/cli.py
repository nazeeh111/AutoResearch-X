"""Command line entry point."""

import argparse
import json
import sys
from pathlib import Path

from .audit import replay, trace
from .common import read
from .contract import POLICIES
from .study import run


def runtime_flags(p, *, search=True):
    p.add_argument("--data", default="work/data", help="pinned split directory")
    p.add_argument("--ssh", help="trusted SSH host with arx installed")
    p.add_argument("--evaluator", help="operator-reviewed Python JSON-lines evaluator")
    p.add_argument(
        "--fresh-worker", action="store_true", help="start a new evaluator process for every job"
    )
    if search:
        p.add_argument("--prior", type=Path, help="matching earlier study with a development bank")
        p.add_argument("--agent", help="operator-reviewed local Python slate ranker")
        p.add_argument("--population", help="pinned OpenEvolve package directory")
        p.add_argument("--ranker", help="local llama.cpp rank executable")
        p.add_argument("--weights", help="matching GGUF file")


def parser():
    root = argparse.ArgumentParser(prog="arx", description="Search, freeze, confirm and replay")
    commands = root.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="build a plan for a committed JSON or Python file")
    init.add_argument("--repo", default=".")
    init.add_argument("--file", required=True, help="tracked path relative to the repository root")
    init.add_argument(
        "--field",
        required=True,
        action="append",
        metavar="NAME=[...]",
        help="JSON choices including the current value, repeat for each edit",
    )
    init.add_argument("--name", required=True)
    init.add_argument("--metric", required=True)
    init.add_argument("--direction", required=True, choices=("min", "max"))
    init.add_argument("--target", required=True, type=float)
    init.add_argument("--margin", type=float, default=0.0)
    init.add_argument("--device", choices=("cpu", "mps", "cuda"), default="cpu")
    for key, default in (
        ("threads", 1),
        ("quantum", 4),
        ("long", 6),
        ("seeds", 5),
        ("history", 8),
        ("search", 12),
    ):
        init.add_argument("--" + key, type=int, default=default)
    init.add_argument("--seconds", type=float, default=600)
    init.add_argument("--reserve-seconds", type=float, help="default 60%% of the time limit")
    for key in ("hourly-usd", "proposal-usd", "max-usd"):
        init.add_argument("--" + key, type=float, default=0.0)
    init.add_argument("--out", type=Path, help="create a new plan file instead of printing JSON")
    test = commands.add_parser(
        "probe", help="check clean starts and continuation on development data"
    )
    test.add_argument("plan", type=Path)
    test.add_argument("--repo", default=".")
    test.add_argument("--seed", type=int, default=17)
    test.add_argument("--timeout", type=float, default=120.0)
    test.add_argument("--evaluator")
    test.add_argument("--data", default="work/data")
    test.add_argument("--ssh")
    pilot = commands.add_parser(
        "calibrate", help="prepare the development bank without running a search"
    )
    pilot.add_argument("plan", type=Path)
    pilot.add_argument("--repo", default=".")
    pilot.add_argument("--seed", type=int, default=17)
    pilot.add_argument("--out", type=Path, required=True)
    runtime_flags(pilot, search=False)
    start = commands.add_parser("run", help="start or resume a study")
    start.add_argument("plan", type=Path)
    start.add_argument("--repo", default=".", help="read-only local Git repository")
    start.add_argument("--revision", default="HEAD")
    start.add_argument("--out", type=Path, required=True)
    start.add_argument("--policies", nargs="+", choices=(*POLICIES, "all"), default=["arx"])
    start.add_argument("--repeats", type=int, default=1)
    start.add_argument("--seed", type=int, default=17)
    start.add_argument("--freeze-only", action="store_true")
    runtime_flags(start)
    resume = commands.add_parser("resume", help="continue with the recorded plan and revision")
    resume.add_argument("study", type=Path)
    resume.add_argument("--repo", default=".")
    runtime_flags(resume)
    verify = commands.add_parser("replay", help="reconstruct every committed decision offline")
    verify.add_argument("study", type=Path)
    verify.add_argument("--trace", metavar="CAMPAIGN")
    cold = commands.add_parser(
        "recompute", help="retrain every pair of a frozen decision from scratch"
    )
    cold.add_argument("study", type=Path)
    cold.add_argument("campaign")
    cold.add_argument("--out", required=True)
    runtime_flags(cold, search=False)
    proof = commands.add_parser(
        "verify-recheck", help="verify a recorded cold run against its original"
    )
    proof.add_argument("study", type=Path)
    proof.add_argument("campaign")
    proof.add_argument("proof", type=Path)
    worker = commands.add_parser("worker", help="supervised stdio worker")
    worker.add_argument("--data", default="work/data")
    worker.add_argument("--phase", choices=("search", "confirm"), required=True)
    dashboard = commands.add_parser("serve", help="watch a study on loopback")
    dashboard.add_argument("study", type=Path)
    dashboard.add_argument("--port", type=int, default=8739)
    html = commands.add_parser("export", help="export a standalone dashboard")
    html.add_argument("study", type=Path, nargs="+", help="one study or several completed studies")
    html.add_argument("--out", required=True, type=Path)
    analysis = commands.add_parser("analyze", help="compute campaign and matched-pair statistics")
    analysis.add_argument("study", type=Path)
    price = commands.add_parser(
        "price", help="simulate the same fixed reservation for every campaign"
    )
    price.add_argument("study", type=Path)
    price.add_argument("--seconds", type=float, help="common deadline up to the recorded ceiling")
    price.add_argument("--hourly-usd", type=float)
    price.add_argument("--proposal-usd", type=float)
    watcher = commands.add_parser("watch", help="live local files without a listening socket")
    watcher.add_argument("study", type=Path)
    watcher.add_argument("--out", type=Path, required=True)
    bridge = commands.add_parser(
        "bridge", help="make a local X/Z Factor certificate and Repair Loop spans"
    )
    bridge.add_argument("study", type=Path)
    bridge.add_argument("campaign")
    bridge.add_argument("--out", type=Path, required=True)
    extract = commands.add_parser(
        "patch", help="write one confirmed patch without changing the target"
    )
    extract.add_argument("study", type=Path)
    extract.add_argument("campaign")
    extract.add_argument("--repo", help="check target file at HEAD before exporting")
    extract.add_argument("--out", type=Path, required=True)
    bundle = commands.add_parser("bundle", help="assemble a local evidence package for review")
    bundle.add_argument("study", type=Path)
    bundle.add_argument("--out", type=Path, required=True)
    bundle.add_argument("--include-weights", nargs="+", default=[], metavar="CAMPAIGN")
    rescore = commands.add_parser("rescore", help="read and evaluate published SafeTensors")
    rescore.add_argument("study", type=Path)
    rescore.add_argument("campaign")
    rescore.add_argument("--data", type=Path, default="work/data")
    inspect = commands.add_parser(
        "inspect", help="validate a plan and print maximum resource commitments"
    )
    inspect.add_argument("plan", type=Path)
    inspect.add_argument("--repo", default=".")
    inspect.add_argument("--policies", nargs="+", choices=(*POLICIES, "all"), default=["arx"])
    inspect.add_argument("--exchange", action="store_true", help="price a multi-finalist search")
    inspect.add_argument("--model", type=Path, help="use this fitted exchange profile")
    inspect.add_argument("--repeats", type=int, default=1)
    inspect.add_argument(
        "--storage-at",
        type=Path,
        default=Path("."),
        help="check free space at an existing output volume directory",
    )
    status = commands.add_parser(
        "status", help="inspect committed jobs in a live or finished study"
    )
    status.add_argument("study", type=Path)
    status.add_argument("campaign", nargs="?")
    status.add_argument("--job", help="select one job in the campaign, default latest receipt")
    status.add_argument("--follow", action="store_true", help="refresh on changes until verified")
    status.add_argument("--interval", type=int, default=5, help="refresh interval in seconds")
    show = commands.add_parser("explain", help="read the paired decision at a glance")
    show.add_argument("study", type=Path)
    show.add_argument("campaign")
    ablation = commands.add_parser("ablate", help="toggle retrieval at each frozen control prefix")
    ablation.add_argument("study", type=Path)
    ablation.add_argument(
        "--refine",
        action="store_true",
        help="bound moves over every possible missing ranker choice",
    )
    ablation.add_argument(
        "--details", action="store_true", help="show each control and alternative"
    )
    diagnostic = commands.add_parser(
        "advise", help="measure prior ordering skill on development pairs only"
    )
    diagnostic.add_argument("study", type=Path)
    campaign = commands.add_parser("search", help="run confirmation exchange on a Git recipe")
    campaign.add_argument("plan", type=Path)
    campaign.add_argument("--repo", default=".")
    campaign.add_argument("--out", type=Path, required=True)
    campaign.add_argument("--revision", default="HEAD")
    campaign.add_argument("--seed", type=int, default=17)
    campaign.add_argument("--slate", type=Path, help="JSON array of scoped changes and hypotheses")
    campaign.add_argument(
        "--model", type=Path, help="fitted scheduler, defaults to the curve prior"
    )
    campaign.add_argument("--attributes", type=Path, help="proposal attributes used by this prior")
    campaign.add_argument(
        "--audit", action="store_true", help="randomize the last test for a rejection audit"
    )
    campaign.add_argument(
        "--reclaim",
        action="store_true",
        help="reassign tests after a failed pair to the next frozen backup",
    )
    campaign.add_argument("--freeze-only", action="store_true")
    runtime_flags(campaign, search=False)
    request = commands.add_parser(
        "exchange", help="price the next batch or freeze the funded shortlist"
    )
    request.add_argument(
        "--history", type=Path, help="operator's JSON array of paid batch receipts"
    )
    request.add_argument(
        "--model", type=Path, help="fitted policy JSON, defaults to curve-only CPU profile"
    )
    request.add_argument(
        "--attributes", type=Path, help="optional JSON matrix of proposal features"
    )
    request.add_argument("--direction", choices=("max", "min"), default="max")
    return root


def execute(args):
    opts = {
        k: v
        for k, v in vars(args).items()
        if k
        in (
            "data",
            "ssh",
            "agent",
            "evaluator",
            "population",
            "ranker",
            "weights",
            "prior",
            "fresh_worker",
        )
        and v
    }
    if args.command == "search":
        from .campaign import run_exchange

        return run_exchange(
            read(args.plan),
            args.repo,
            args.out,
            revision=args.revision,
            seed=args.seed,
            options=opts,
            slate=read(args.slate) if args.slate else None,
            attributes=read(args.attributes) if args.attributes else None,
            model=read(args.model) if args.model else None,
            audit=args.audit,
            reclaim=args.reclaim,
            freeze_only=args.freeze_only,
        )
    if args.command == "exchange":
        from .tickets import next_action

        return next_action(
            read(args.history) if args.history else [],
            model=read(args.model) if args.model else None,
            attributes=read(args.attributes) if args.attributes else None,
            direction=args.direction,
        )
    if args.command == "init":
        from .onboard import from_flags

        plan = from_flags(args)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8") as f:
                json.dump(plan, f, allow_nan=False, indent=2)
                f.write("\n")
            return {"plan": str(args.out)}
        return plan
    if args.command == "calibrate":
        from .onboard import calibrate

        return calibrate(read(args.plan), args.repo, args.out, seed=args.seed, options=opts)
    if args.command == "probe":
        from .onboard import probe

        return probe(read(args.plan), args.repo, options=opts, seed=args.seed, timeout=args.timeout)
    if args.command == "advise":
        from .diagnostics import advise

        return advise(args.study)
    if args.command == "ablate":
        if args.refine:
            from .bounds import refine_moves

            return refine_moves(args.study, details=args.details)
        from .ablation import ablate

        return ablate(args.study, details=args.details)
    if args.command == "status":
        from .progress import console

        return console(args)
    if args.command == "explain":
        from .terminal import explain

        print(explain(args.study, args.campaign))
        return None
    if args.command == "inspect":
        from .common import check
        from .contract import ceiling, snapshot
        from .storage import checkpoint_space

        plan = read(args.plan)
        snap = snapshot(plan, args.repo)
        b, p = plan["budget"], plan["protocol"]
        pol = POLICIES if args.policies == ["all"] else args.policies
        check(
            1 <= args.repeats <= 1000 and len(set(pol)) == len(pol) and set(pol) <= set(POLICIES),
            "campaign selection",
        )
        n = len(pol) * args.repeats
        check(n * ceiling(plan) <= b["max_usd"], "study would exceed maximum cost")
        if args.exchange:
            import math

            from .exchange import plan_of
            from .tickets import default_model

            rule = plan_of(read(args.model) if args.model else default_model())
            check(pol == ["arx"] and n == 1, "inspect one exchange campaign at a time")
            check(
                rule.horizon == p["long"] and rule.restarts == p["seeds"] and p["history"] == 0,
                "exchange requires matching long and seeds with history=0",
            )
            check(
                math.prod(len(v) for v in plan["scope"]["fields"].values()) > rule.size,
                "too few distinct edits",
            )
            minimum = rule.slots - len(rule.checkpoints) + 1
            required = 8 + 2 * (rule.total - rule.reserve(len(rule.checkpoints) - 1))
            check(required <= b["search"], f"allow at least {required} search units for this model")
            units = 8 + 2 * (rule.total + rule.restarts * rule.horizon)
            estimate = checkpoint_space(plan, n, directory=args.storage_at, units=units)
            return {
                "commit": snap["commit"],
                "input_sha256": snap["sha256"],
                "evaluator": plan["evaluator"],
                "file": plan["scope"]["file"],
                "mutable": sorted(plan["scope"]["fields"]),
                "proposals": rule.size,
                "max_search_units": required,
                "min_confirmation_jobs": 2 * (minimum + 1) * rule.restarts,
                "max_confirmation_jobs": 2 * (rule.slots + 1) * rule.restarts,
                "total_units": units,
                "steps": p["quantum"] * units,
                "max_worker_s": b["seconds"],
                "reserve_seconds": b["reserve_seconds"],
                "max_usd": ceiling(plan),
                **({"checkpoint_storage": estimate} if estimate else {}),
            }
        check(not args.model, "use --exchange with a fitted model")
        estimate = checkpoint_space(plan, n, directory=args.storage_at)
        return {
            "commit": snap["commit"],
            "input_sha256": snap["sha256"],
            "evaluator": plan["evaluator"],
            "file": plan["scope"]["file"],
            "mutable": sorted(plan["scope"]["fields"]),
            "campaigns": n,
            **({"checkpoint_storage": estimate} if estimate is not None else {}),
            "proposal_calls": n * b["search"],
            "confirmation_jobs": n * 4 * p["seeds"],
            "max_units": p["quantum"]
            * (2 * p["history"] + n * (2 + b["search"] + 4 * p["seeds"] * p["long"])),
            "reserve_seconds_each": b["reserve_seconds"],
            "max_worker_s": n * b["seconds"],
            "max_usd": n * ceiling(plan),
        }
    if args.command == "patch":
        from .artifacts import promotion

        return promotion(args.study, args.campaign, args.out, args.repo)
    if args.command == "bundle":
        from .artifacts import bundle

        return bundle(args.study, args.out, args.include_weights)
    if args.command == "rescore":
        from .artifacts import rescore

        return rescore(args.study, args.campaign, args.data)
    if args.command == "bridge":
        from .bridges import exports

        return exports(args.study, args.campaign, args.out)
    if args.command == "watch":
        from .dashboard import watch

        try:
            return watch(args.study, args.out)
        except KeyboardInterrupt:
            return None
    if args.command == "serve":
        from .dashboard import serve

        return serve(args.study, args.port)
    if args.command == "export":
        from .dashboard import export

        return export(args.study, args.out)
    if args.command == "price":
        from .pricing import price

        return price(
            args.study,
            seconds=args.seconds,
            hourly_usd=args.hourly_usd,
            proposal_usd=args.proposal_usd,
        )
    if args.command == "analyze":
        from .metrics import analyze

        return analyze(args.study)
    if args.command == "worker":
        from .worker import serve

        return serve(args.data, args.phase)
    if args.command == "replay":
        if (args.study / "exchange.json").is_file():
            from .campaign import replay_exchange

            report = replay_exchange(args.study)
            if args.trace:
                trial = str(int(args.trace))
                if trial not in report.get("outcomes", {}):
                    raise ValueError("trial was not confirmed")
                return {
                    "result": report["outcomes"][trial],
                    "freeze": report["freeze"],
                    "jobs": [
                        r
                        for name in ("-1", trial)
                        for r in read(args.study / "traces" / ("confirm-" + name + ".json"))["rows"]
                    ],
                }
            return report
        if args.trace:
            return trace(args.study, args.trace)
        return {
            k: {"verdict": v["verdict"], "head": v["head"]} for k, v in replay(args.study).items()
        }
    if args.command == "verify-recheck":
        from .verify import verify_recheck

        return verify_recheck(args.study, args.campaign, args.proof)
    if args.command == "recompute":
        from .verify import recompute

        return recompute(args.study, args.campaign, args.out, opts)
    if args.command == "run":
        return run(
            read(args.plan),
            args.repo,
            args.out,
            revision=args.revision,
            seed=args.seed,
            repeats=args.repeats,
            options=opts,
            freeze_only=args.freeze_only,
            policies=POLICIES if args.policies == ["all"] else args.policies,
        )
    if args.command == "resume":
        if (args.study / "exchange.json").is_file():
            from .campaign import run_exchange, validate_header

            header = read(args.study / "exchange.json")
            validate_header(header)
            slate = None
            if header["supplied"]:
                fields = header["plan"]["scope"]["fields"]
                slate = [
                    {
                        "changes": {k: entry["recipe"][k] for k in fields},
                        "hypothesis": entry["hypothesis"],
                    }
                    for entry in header["proposals"]
                ]
            return run_exchange(
                header["plan"],
                args.repo,
                args.study,
                revision=header["base"]["commit"],
                seed=header["seed"],
                options=opts,
                slate=slate,
                model=header["model"],
                attributes=header["attributes"],
                audit=header["audit"],
                reclaim=header["reclaim"],
            )
        header = read(args.study / "study.json")
        return run(
            header["plan"],
            args.repo,
            args.study,
            revision=header["base"]["commit"],
            seed=header["seed"],
            repeats=header["repeats"],
            policies=header["policies"],
            options=opts,
        )


def main():
    args = parser().parse_args()
    try:
        output = execute(args)
        if output is not None:
            print(json.dumps(output, allow_nan=False, indent=2, sort_keys=True))
        if args.command in ("run", "resume") and any(
            isinstance(x, dict) and x.get("reason") == "incomplete evidence"
            for x in output.values()
        ):
            return 3
        return 0
    except (ValueError, KeyError, OSError, RuntimeError) as e:
        print("arx:", e, file=sys.stderr)
        return 2
