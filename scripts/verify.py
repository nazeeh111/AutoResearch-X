"""Independent file inventory and outcome checks for the public release."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

from panel import PANELS
from results import STUDIES, generate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import replay, trace  # noqa: E402
from arx.common import check, digest, read  # noqa: E402
from arx.diagnostics import advise  # noqa: E402
from arx.verify import verify_recheck  # noqa: E402
from arx.worker import QWEN  # noqa: E402

EVIDENCE = ROOT / "evidence"
# The separately retained executable used by both measured panels, read back
# against the pre-test registration. A fresh platform build need not match.
MEASURED_RANKER = "482de239a405655c0734ea28b151d739908835770708e8f8c3e8e32f14f4df1f"


def manifest(root):
    entries = []
    for f in sorted(root.rglob("*")):
        relative = f.relative_to(root)
        check(not f.is_symlink(), "symlink in evidence")
        if f.is_dir() or f.name == "SHA256SUMS" or f.name == "README.md":
            continue
        check(
            f.suffix in (".json", ".csv", ".patch", ".safetensors", ".v", ".txt", ".md")
            and not any(p.startswith(".") or p in ("private", "work") for p in relative.parts),
            "unexpected release file " + str(relative),
        )
        with f.open("rb") as fp:
            entries.append(
                hashlib.file_digest(fp, "sha256").hexdigest() + "  " + str(relative) + "\n"
            )
    return "".join(entries)


def check_manifest(root):
    contents = manifest(root)
    check(contents == (root / "SHA256SUMS").read_text(), "file list or hash changed")
    print(f"Verified {len(contents.splitlines())} public files", flush=True)


def verify_gate(name):
    """Recompute the strict all-pairs comparison without the engine's aggregation code."""
    root = EVIDENCE / name
    h = read(root / "study.json")
    plan = h["plan"]
    if name == "followup":
        ref, example, _, _, policies = PANELS["bytes"]
        seed, blocks = 41322, 1
    else:
        ref, example, seed, blocks, policies = PANELS[name]
    check(
        h["base"]["commit"] == ref and seed == h["seed"] and h["repeats"] == blocks,
        "unexpected study registration",
    )
    check(plan == read(ROOT / "examples" / example / "plan.json"), "different plan at checkout")
    check(
        (ROOT / plan["scope"]["file"]).read_bytes() == h["base"]["raw"].encode(),
        "different input at checkout",
    )
    expected = {}
    if name in ("dispatch", "repair", "packing"):
        expected["evaluator"] = digest((ROOT / "examples" / example / "evaluate.py").read_bytes())
    if name == "dispatch":
        expected["agent"] = digest((ROOT / "examples/dispatch/agent.py").read_bytes())
    if name == "bytes":
        from prefixes import record

        record(root)
    if name in ("bytes", "followup"):
        expected.update(weights=QWEN, ranker=MEASURED_RANKER)
        check(
            read(EVIDENCE / "followup-plan.json")["additional_panel"]["runtime"] == expected,
            "ranker differs from the pre-test registration",
        )
    check(h["runtime"] == expected, "agent or evaluator drift")
    if name == "packing":
        pilot = EVIDENCE / "packing-pilot"
        receipt = read(pilot / "receipt.json")
        old = read(pilot / "study.json")
        check(
            old["base"] == h["base"]
            and old["plan"] == plan
            and old["runtime"] == expected
            and old["seed"] == 80201,
            "different pilot",
        )
        check(receipt["study"] == h["reuse"]["origin"] == digest(old), "pilot source")
        check(advise(pilot) == receipt["screen"], "pilot screening")
        check(receipt["screen"]["prior_head"] == h["reuse"]["head"], "pilot chain")
        check(
            read(pilot / "traces/history.json")["rows"]
            == read(root / "traces/history.json")["rows"],
            "different history on import",
        )
    if policies != ["all"]:
        check(policies == h["policies"], "different policies")
    else:
        check(len(h["policies"]) == 7, "incomplete policy panel")
    check(read(EVIDENCE / "advice.json")[name] == advise(root), "different bank diagnostic")
    outcomes = read(root / "decisions.json")
    frozen = read(root / "freeze.json")
    check(len(outcomes) == blocks * len(h["policies"]), "missing treatment")
    n = plan["protocol"]["seeds"]
    long = plan["protocol"]["long"] * plan["protocol"]["quantum"]
    sign = 1 if plan["objective"]["direction"] == "min" else -1
    for key, decision in outcomes.items():
        rows = read(root / "traces" / (key + ".json"))["rows"]
        seal = frozen["campaigns"][key]
        if "settings" not in decision:
            check(
                decision["verdict"] == "retain"
                and (
                    any("error" in row for row in rows) or seal["reason"] == "calibration failure"
                ),
                "unexplained missing evidence",
            )
            continue
        tests = rows[seal["count"] :]
        check(
            len(tests) == 4 * n
            and all(
                t["start"] == 0 and t["end"] == long and t["seal"] == digest(frozen) for t in tests
            ),
            "long confirmation binding",
        )
        differences = []
        for split in ("final", "transfer"):
            for i in range(n):
                pair = [
                    next(r for r in tests if r["id"] == f"{split}-{i:02d}-{role}")
                    for role in ("baseline", "candidate")
                ]
                check(
                    pair[0]["recipe"] == h["base"]["recipe"]
                    and pair[1]["recipe"] == seal["recipe"],
                    "wrong weights or recipe",
                )
                check(pair[0]["seed"] == pair[1]["seed"], "unpaired")
                differences.append(sign * (pair[0]["score"] - pair[1]["score"]))
        approved = min(differences) > plan["objective"]["margin"]
        check(approved == (decision["verdict"] == "promote"), "gate discrepancy")
        if approved:
            args = ["git", "apply", "--check", str(root / "patches" / (key + ".patch"))]
            subprocess.run(args, cwd=ROOT, check=True)
    if name in ("rtl", "bytes", "followup"):
        from checkpoints import check_index, jobs

        header, groups = jobs(root, checked=True)
        check_index(header, groups, read(EVIDENCE / "weights" / (name + ".json")))
        if name in ("bytes", "followup"):
            from partials import verify as verify_partials

            verify_partials(name, root)
        if name == "rtl":
            from rtl_check import check_table

            check_table(root, EVIDENCE / "analysis/rtl-circuits.json", verify=True)
    proofs = EVIDENCE / "rechecks" / name
    for proof in sorted(proofs.glob("*/readback.json")):
        check(
            verify_recheck(root, proof.parent.name, proof.parent)["checked"] == 4 * n,
            "cold verification",
        )
        origin = read(proof.parent / "checkout.json")
        check(
            origin["readback"] == digest(read(proof))
            and origin["study"] == name
            and origin["campaign"] == proof.parent.name
            and len(origin["controller_commit"]) == 40,
            "recheck origin mismatch",
        )
        print(f"{name}   {proof.parent.name}   {4 * n} independent jobs", flush=True)
    if name == "dispatch":
        case = "r000-arx"
        origin = read(proofs / case / "checkout.json")
        session = read(ROOT / "media/cli.json")
        inspect, summary, recorded, example, cold = session["commands"]
        # Only the reader description differs when opening a v2 record with v3.
        current = trace(root, case)
        recorded_engine = recorded["original_reader"]
        check(
            recorded_engine == {"version": 2, "reader": "identical", "source": h["source"]}
            and current["engine"]["source"] == h["source"],
            "mismatched reader",
        )
        check(
            digest({**current, "engine": recorded_engine}) == recorded["digest"]
            and session["checkout"] == inspect["result"]["commit"] == origin["controller_commit"]
            and cold["result"] == read(proofs / case / "readback.json"),
            "CLI proof differs",
        )
        check(
            example["decision"]["verdict"] == "retain"
            and "Decision     PROMOTE" in summary["lines"],
            "wrong demonstration",
        )
        connections = read(EVIDENCE / "connections.json")
        check(
            connections["campaign"] == case and connections["head"] == outcomes[case]["head"],
            "unexpected adapter campaign",
        )
    if name == "followup":
        from interrupted import TARGET, check_attempt

        check_attempt(TARGET)
    if name == "compression":
        from compression_reference import audit

        audit(verify=True, checked=True)
    if name == "packing":
        from check_packing import check_deployment

        check_deployment()
    print(f"{name}   {len(outcomes)} independent gate checks", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--study",
        choices=(*STUDIES, "followup"),
        action="append",
        help="verify selected panel only",
    )
    p.add_argument(
        "--tables", action="store_true", help="rebuild and compare every numerical table"
    )
    p.add_argument("--diagnostics", action="store_true", help="regenerate simulated interventions")
    p.add_argument("--inventory", action="store_true", help="only check the public file inventory")
    args = p.parse_args()
    if not args.study or args.inventory:
        check_manifest(EVIDENCE)
    if args.inventory:
        return
    for name in args.study or (*STUDIES, "followup"):
        if args.tables:
            generate(EVIDENCE, name, verify=True)
        else:
            replay(EVIDENCE / name)
        verify_gate(name)
    if args.diagnostics:
        from repeatability import verify as verify_archive
        from replay_interventions import replay as replay_simulation

        verify_archive()
        replay_simulation(EVIDENCE / "interventions")
    if not args.study:
        from checkpoints import check_index, jobs
        from holdout import inspect
        from novel_weights import check_index as check_large
        from outage import audit as audit_outage
        from partials import verify as verify_partials
        from readout_results import generate as selection
        from score_archives import PANELS as neural_panels
        from score_archives import check as forward_check
        from transfer import run

        inspect(EVIDENCE, checked=True)
        selection(EVIDENCE, verify=True, checked=True)
        verify_partials("readout", EVIDENCE / "readout")
        h, groups = jobs(EVIDENCE / "readout", checked=True)
        check_index(h, groups, read(EVIDENCE / "weights/readout.json"))
        audit_outage(EVIDENCE / "bytes", EVIDENCE / "outage", checked=True)
        h, groups = jobs(EVIDENCE / "outage", checked=True)
        check_index(h, groups, read(EVIDENCE / "weights/outage.json"))
        run(EVIDENCE / "bytes", EVIDENCE / "novel", verify=True)
        check_large(EVIDENCE / "novel", read(EVIDENCE / "weights/novel.json"))
        for name in neural_panels:
            forward_check(name)
        if args.tables:
            from accounting import generate as costs
            from actions import generate as audit_actions
            from horizons import run as forecast
            from summary import generate as publish_tables

            from paper import render

            forecast(EVIDENCE / "bytes", EVIDENCE / "horizons", verify=True)
            audit_actions(verify=True)
            costs(verify=True)
            publish_tables(verify=True)
            render(verify=True)
    print("Ledger verification complete. Use recompute to train anew.")


if __name__ == "__main__":
    main()
