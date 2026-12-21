"""Exercise both pinned external tools on a real accepted campaign, locally."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from connect import FACTOR, REPAIR, extract
from prepare import ROOT, WORK, fetch

sys.path.insert(0, str(ROOT))
from arx.bridges import exports  # noqa: E402
from arx.common import check, digest, read  # noqa: E402


def check_tools(factor=None, repair=None, exchange=False):
    WORK.mkdir(parents=True, exist_ok=True)
    case = Path(tempfile.mkdtemp(prefix="adapters-", dir=WORK))
    if exchange:
        panel = ROOT / "study/results/packing"
        expectation = read(panel / "verdict.json")
        name = str(expectation["selected"])
    else:
        panel = ROOT / "evidence/dispatch"
        name = "r000-arx"
        expectation = read(panel / "decisions.json")[name]
    packet = case / "packet"
    info = exports(panel, name, packet)
    extract(
        repair or fetch("nazeeh111/Repair-Loop", REPAIR),
        REPAIR,
        case / "lookup",
        ["repair_loop", "LICENSE"],
    )
    extract(
        factor or fetch("nazeeh111/Z-Factor", FACTOR),
        FACTOR,
        case / "verifier",
        ["research", "xfactor.py", "zfactor.py", "research_policy.py", "integrations", "LICENSE"],
    )
    env = {
        "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
        "HOME": str(case),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    def execute(*args, cwd=case, standard_input=None):
        proc = subprocess.run(
            [sys.executable, "-B", *args],
            text=True,
            capture_output=True,
            input=standard_input,
            env=env,
            cwd=cwd,
            timeout=300,
        )
        if proc.returncode:
            (case / "failure.log").write_text(proc.stderr + proc.stdout)
            raise RuntimeError(
                "external command failed, inspect the local failure.log in " + str(case)
            )
        raw = proc.stdout
        if raw.startswith("Run directory:"):
            raw = raw.partition("\n")[2]
        return json.loads(raw)

    runner = case / "verifier" / "research"
    record = execute(
        "-I",
        runner,
        "--record",
        packet / "answer.json",
        "--goal-file",
        packet / "objective.txt",
        "--config",
        packet / "config.json",
        "--run",
        case / "casefile",
    )
    trace = execute("-I", runner, "--trace", case / "casefile")
    check(record["status"] == "verified" and record["completed"] == 1, "certificate not accepted")
    check(
        len(trace["findings"]) == 1
        and trace["findings"][0]["state"] == "current"
        and trace["findings"][0]["status"] == "verified",
        "unexpected trace",
    )
    for file in ("pairs.json", "objective.txt", "check.py"):
        check(
            record["latest"]["evidence_sha256"][file] == digest((packet / file).read_bytes()),
            "unexpected certificate evidence",
        )
    check(read(packet / "pairs.json")["head"] == expectation["head"], "wrong campaign head")
    # Negative control. The same inputs must not validate a reversed verdict.
    answer = read(packet / "answer.json")
    check(answer["certificate"]["verdict"] == "promote", "wrong reference case")
    answer["certificate"]["verdict"] = "retain"
    answer["claim"] = "The rule returns retain on these pairs."
    negative = execute(
        "-I",
        "check.py",
        cwd=packet,
        standard_input=json.dumps(
            {"objective": (packet / "objective.txt").read_text(), "response": answer}
        ),
    )
    check(negative["status"] == "unresolved", "counterfactual claim passed")
    spans = execute(
        "-m", "repair_loop", "import", packet / "otlp.json", "--summary", cwd=case / "lookup"
    )
    check(
        len(spans) == info["spans"] and len({s["span"] for s in spans}) == len(spans),
        "lost, merged or repeated spans",
    )
    check(
        all(s["component"] == "tool" and s["bound"] is False and not s["error"] for s in spans),
        "unexpected span meaning",
    )
    return {
        "study": panel.name,
        "campaign": name,
        "head": expectation["head"],
        "pairs_sha256": info["pairs_sha256"],
        "factor": {
            "revision": FACTOR,
            "status": record["status"],
            "claim": record["latest"]["verified_claim"],
            "trace_status": trace["findings"][0]["status"],
            "reversed_verdict_check": negative["status"],
        },
        "repair_loop": {
            "revision": REPAIR,
            "spans": len(spans),
            "bound": 0,
            "input_sha256": digest((packet / "otlp.json").read_bytes()),
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--factor", type=Path, help="local checkout containing the pinned X/Z Factor revision"
    )
    p.add_argument(
        "--repair", type=Path, help="local checkout containing the pinned Repair Loop revision"
    )
    p.add_argument(
        "--out", type=Path, help="create a new receipt instead of comparing the published one"
    )
    p.add_argument("--exchange", action="store_true", help="verify the new packing campaign")
    args = p.parse_args()
    if args.out and args.out.exists():
        p.error("choose an unused output file")
    result = check_tools(args.factor, args.repair, args.exchange)
    content = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        with args.out.open("x") as f:
            f.write(content)
    else:
        proof = "study/results/connections.json" if args.exchange else "evidence/connections.json"
        check(result == read(ROOT / proof), "adapter receipt differs")
    print(content, end="")
