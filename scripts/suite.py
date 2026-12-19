"""Two-phase reproducer. All selected studies freeze before any confirmation starts."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from panel import PANELS, ROOT, environment
from results import generate

sys.path.insert(0, str(ROOT))
from arx.audit import verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, read, source_id  # noqa: E402
from arx.contract import POLICIES  # noqa: E402
from arx.study import exclusive  # noqa: E402


def registration(names, *, byte_workers=0):
    check(
        names and len(set(names)) == len(names) and set(names) <= set(PANELS) | {"followup"},
        "select distinct pinned studies",
    )
    check("followup" not in names or "bytes" in names, "include the primary bytes study")
    check(
        not byte_workers or ("bytes" in names and 1 <= byte_workers <= PANELS["bytes"][3]),
        "select one to six primary block workers",
    )
    panels = {}
    for name in names:
        commit, example, seed, repeats, policies = PANELS["bytes" if name == "followup" else name]
        if name == "followup":
            seed, repeats = 41322, 1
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
    if "followup" in panels:
        panels["followup"]["controller"] = source_id()
    if byte_workers:
        panels["bytes"]["workers"] = byte_workers
        panels["bytes"]["scheduler"] = digest((ROOT / "scripts/confirm_blocks.py").read_bytes())
    return {"panels": panels, "order": list(names)}


def launch(args, root, name, phase):
    command = [
        sys.executable,
        "-B",
        "-u",
        str(ROOT / "scripts/panel.py"),
        "bytes" if name == "followup" else name,
        "--out",
        str(root / name),
    ]
    if name == "followup":
        command.append("--followup")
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
    if phase == "confirm" and name == "bytes" and args.byte_workers:
        command = [
            str(environment("bytes", args.current_python)),
            "-B",
            "-u",
            str(ROOT / "scripts/confirm_blocks.py"),
            str(root / name),
            "--workers",
            str(args.byte_workers),
        ]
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
        if "controller" in record:
            check(record["controller"] == header["source"], "unexpected follow-up engine")
        if "workers" in record:
            from confirm_blocks import schedule

            proposed = schedule(header, seal, record["workers"])
            check(proposed["scheduler"] == record["scheduler"], "different scheduler")
            path = root / k / "blocks.json"
            if path.exists():
                check(read(path) == proposed, "changed worker allocation")
        verify_freeze(root / k, header, seal)
        frozen[k] = digest(seal)
    return {"registration": digest(reg), "freeze": frozen}


def suite(args):
    names = list(args.studies or PANELS)
    if args.with_followup:
        names.append("followup")
    reg = registration(names, byte_workers=args.byte_workers)
    if args.plan_only:
        print(json.dumps(reg, indent=2))
        return
    os.environ.update(
        PYTHONHASHSEED="0",
        VECLIB_MAXIMUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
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
    p.add_argument(
        "--with-followup",
        action="store_true",
        help="also freeze and report the separate v3 byte panel",
    )
    p.add_argument(
        "--byte-workers", type=int, default=0, help="confirm primary blocks in disjoint CPU lanes"
    )
    p.add_argument("--factor", type=Path)
    p.add_argument("--repair", type=Path)
    try:
        suite(p.parse_args())
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(str(e)) from e
