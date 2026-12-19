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
    if search:
        p.add_argument("--agent", help="operator-reviewed local Python slate ranker")
        p.add_argument("--population", help="pinned OpenEvolve package directory")
        p.add_argument("--ranker", help="local llama.cpp rank executable")
        p.add_argument("--weights", help="matching GGUF file")


def parser():
    root = argparse.ArgumentParser(prog="arx", description="Search, freeze, confirm and replay")
    commands = root.add_subparsers(dest="command", required=True)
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
    worker = commands.add_parser("worker", help="supervised stdio worker")
    worker.add_argument("--data", default="work/data")
    worker.add_argument("--phase", choices=("search", "confirm"), required=True)
    return root


def execute(args):
    opts = {
        k: v
        for k, v in vars(args).items()
        if k in ("data", "ssh", "agent", "evaluator", "population", "ranker", "weights") and v
    }
    if args.command == "worker":
        from .worker import serve

        return serve(args.data, args.phase)
    if args.command == "replay":
        if args.trace:
            return trace(args.study, args.trace)
        return {
            k: {"verdict": v["verdict"], "head": v["head"]} for k, v in replay(args.study).items()
        }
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
