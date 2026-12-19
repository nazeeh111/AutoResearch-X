"""Two-phase reproducer. All selected studies freeze before any confirmation starts."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from panel import PANELS, ROOT
from results import generate

sys.path.insert(0, str(ROOT))
from arx.audit import verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.contract import POLICIES  # noqa: E402
from arx.study import exclusive  # noqa: E402


def registration(names):
    check(
        names and len(set(names)) == len(names) and set(names) <= set(PANELS),
        "select distinct pinned studies",
    )
    panels = {}
    for name in names:
        commit, example, seed, repeats, policies = PANELS[name]
        plan = read(ROOT / "examples" / example / "plan.json")
        b = plan["budget"]
        check(
            b["hourly_usd"] == b["proposal_usd"] == b["max_usd"] == 0,
            "only unbilled example panels",
        )
        methods = list(POLICIES) if policies == ["all"] else list(policies)
        n = len(methods) * repeats
        panels[name] = {
            "commit": commit,
            "seed": seed,
            "blocks": repeats,
            "methods": methods,
            "plan": digest(plan),
            "campaigns": n,
            "worker_ceiling_s": n * b["seconds"],
            "confirmation_jobs": n * 4 * plan["protocol"]["seeds"],
        }
    return {"panels": panels, "order": list(names)}


def launch(args, root, name, phase):
    command = [
        sys.executable,
        "-B",
        "-u",
        str(ROOT / "scripts/panel.py"),
        name,
        "--out",
        str(root / name),
    ]
    if args.current_python:
        command.append("--current-python")
    if phase == "prepare":
        command.append("--prepare-only")
    if phase == "search":
        command.append("--freeze-only")
    for key in ("factor", "repair"):
        local = getattr(args, key)
        if local:
            command.extend(["--" + key, str(local.resolve())])
    log = root / (name + ".log")
    print(f"{phase}   {name}   {log}", flush=True)
    with log.open("ab") as stream:
        status = subprocess.run(
            command, stdout=stream, stderr=subprocess.STDOUT, cwd=ROOT
        ).returncode
    check(
        status == 0 or (phase == "confirm" and (root / name / "decisions.json").is_file()),
        f"panel process stopped, inspect {log}",
    )


def validate_freezes(root, reg):
    frozen = {}
    for k in reg["order"]:
        record = reg["panels"][k]
        header = read(root / k / "study.json")
        seal = read(root / k / "freeze.json")
        check(
            header["base"]["commit"] == record["commit"]
            and header["seed"] == record["seed"]
            and header["repeats"] == record["blocks"]
            and header["policies"] == record["methods"]
            and digest(header["plan"]) == record["plan"],
            "changed registration for " + k,
        )
        verify_freeze(root / k, header, seal)
        frozen[k] = digest(seal)
    return {"registration": digest(reg), "freeze": frozen}


def suite(args):
    names = args.studies or list(PANELS)
    reg = registration(names)
    if args.plan_only:
        print(json.dumps(reg, indent=2))
        return
    dest = args.out.resolve()
    with exclusive(dest):
        manifest = dest / "registration.json"
        seal = dest / "suite-freeze.json"
        if manifest.exists():
            check(reg == read(manifest), "selected panels changed. Use the registered arguments")
        else:
            check(set(x.name for x in dest.iterdir()) == {".lock"}, "choose an empty output")
            atomic(manifest, reg)
        if args.prepare_only:
            for k in names:
                launch(args, dest, k, "prepare")
            return
        if not seal.exists():
            for k in names:
                check(
                    not (dest / k / "decisions.json").exists(), "decision predates the joint freeze"
                )
                for path in (dest / k / "traces").glob("r*.json"):
                    check(
                        all(r["phase"] == "search" for r in read(path)["rows"]),
                        "test receipt predates the joint freeze",
                    )
            for k in names:
                if not (dest / k / "freeze.json").is_file():
                    launch(args, dest, k, "search")
            atomic(seal, validate_freezes(dest, reg))
        else:
            check(read(seal) == validate_freezes(dest, reg), "changed campaign after joint freeze")
        print("Verified joint freeze", digest(read(seal)), flush=True)
        if args.freeze_only:
            return
        failures = 0
        for k in names:
            check(
                digest(read(dest / k / "freeze.json")) == read(seal)["freeze"][k],
                "nomination changed for " + k,
            )
            if not (dest / k / "decisions.json").is_file():
                launch(args, dest, k, "confirm")
            data = generate(dest, k)
            failures += data["failures"]
        print(f"{len(names)} panels verified under {dest} with {failures} incomplete campaigns.")
        if failures:
            raise SystemExit(3)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("studies", nargs="*", metavar="NAME", help="default all of " + ", ".join(PANELS))
    p.add_argument("--out", type=Path, default=ROOT / "runs/suite")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--prepare-only", action="store_true")
    mode.add_argument("--freeze-only", action="store_true")
    p.add_argument("--current-python", action="store_true")
    p.add_argument("--factor", type=Path)
    p.add_argument("--repair", type=Path)
    try:
        suite(p.parse_args())
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(str(e)) from e
