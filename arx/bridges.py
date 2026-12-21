"""Explicit local interchange. Neither recipient acquires release authority."""

from pathlib import Path

from .audit import replay
from .common import atomic, check, digest, read
from .ledger import Ledger
from .study import paired_rows


def exports(root, campaign, output):
    root, output = Path(root), Path(output)
    if (root / "exchange.json").is_file():
        from .campaign import replay_exchange

        report = replay_exchange(root)
        check(str(campaign) in report.get("outcomes", {}), "trial needs complete paired scores")
        header = read(root / "exchange.json")
        verdict = report["outcomes"][str(campaign)]
        check("settings" in verdict, "partial confirmations cannot supply a paired certificate")
        head = report["head"]
        rows = [r for path in (root / "traces").glob("*.json") for r in read(path)["rows"]]
        rows.sort(key=lambda r: int(r["id"][1:]))
        check(digest(rows) == head, "wrong campaign head")
        pairs = [r for r in rows if r["phase"] == "confirm" and r["trial"] in (-1, int(campaign))]
    else:
        verdict = replay(root, campaign)[campaign]
        check("settings" in verdict, "requires a complete paired outcome")
        header = read(root / "study.json")
        seal = read(root / "freeze.json")["campaigns"][campaign]
        log = Ledger(root, campaign, digest(header))
        head, rows = log.head, log.rows
        pairs = rows[seal["count"] :]
    obj = header["plan"]["objective"]
    output.mkdir(parents=True, exist_ok=False)
    proof = {
        "head": head,
        "seeds": header["plan"]["protocol"]["seeds"],
        "direction": obj["direction"],
        "margin": obj["margin"],
        "pairs": paired_rows(pairs),
    }
    atomic(output / "pairs.json", proof)
    fingerprint = digest((output / "pairs.json").read_bytes())
    question = f"Given the scores in pairs.json with SHA-256 {fingerprint}, does the paired rule promote or retain?\n"
    answer = {
        "strategy": "Compare the signed change in every pair with the required margin.",
        "claim": f"The rule returns {verdict['verdict']} on these pairs.",
        "research_check": {
            "local_calculation": "The claim concerns only the registered score file."
        },
        "certificate": {"sha256": fingerprint, "head": head, "verdict": verdict["verdict"]},
    }
    atomic(output / "objective.txt", question.encode())
    atomic(output / "answer.json", answer)
    atomic(output / "check.py", Path(__file__).with_name("certificate.py").read_bytes())
    atomic(
        output / "config.json",
        {
            "verifier": ["python3", "-I", "-B", "check.py"],
            "evidence_files": ["objective.txt", "pairs.json", "check.py"],
            "memory": False,
            "timeout": 120,
        },
    )
    # Content-minimal export to Repair Loop's generic OTLP summary reader.
    spans = []
    for row in rows:
        span_id = digest([head, row["id"]])[:16]
        category = "tool"
        attrs = [
            ("gen_ai.operation.name", category),
            ("arx.phase", row["phase"]),
            ("arx.job", row["id"]),
            ("arx.duration_s", str(row["cost"]["wall_s"])),
        ]
        spans.append(
            {
                "traceId": head[:32],
                "spanId": span_id,
                "kind": 1,
                "name": "arx." + row["phase"],
                "status": {"code": 2 if "error" in row else 1},
                "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs],
            }
        )
    check(len(spans) <= 4096, "Repair Loop accepts up to 4096 spans per import")
    atomic(
        output / "otlp.json",
        {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "arx"}, "spans": spans}]}]},
    )
    return {
        "campaign": campaign,
        "directory": str(output),
        "pairs_sha256": fingerprint,
        "spans": len(spans),
    }
