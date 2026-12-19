"""Cold reconstruction from the input recipe and recorded seeds, independent of candidate jobs."""

import math
from pathlib import Path

from .audit import replay
from .common import atomic, check, digest, read
from .contract import decision
from .ledger import Ledger
from .provenance import engine
from .study import campaign_names, exclusive, paired_jobs, paired_rows
from .worker import Runtime, runtime_identity


def recompute(root, campaign, out, options=None):
    """Rerun every pair for one frozen campaign. No saved model state is required."""
    options = options or {}
    root, out = Path(root), Path(out)
    saved = replay(root, campaign)[campaign]
    header = read(root / "study.json")
    engine(header, cold=True)
    check(
        runtime_identity(options).get("evaluator") == header["runtime"].get("evaluator"),
        "different evaluator",
    )
    freeze = read(root / "freeze.json")
    seal = freeze["campaigns"][campaign]
    check("settings" in saved and seal["candidate"], "no complete decision to retrain")
    rep = next(i for key, i, _ in campaign_names(header) if key == campaign)
    original = Ledger(root, campaign, digest(header))
    plan = header["plan"]
    with exclusive(out):
        proof = Ledger(out, campaign, digest([original.head, digest(freeze)]))
        rt = Runtime("confirm", options)
        try:
            for i, (label, role, job) in enumerate(paired_jobs(header, rep, seal["recipe"])):
                if i < len(proof.rows):
                    row = proof.rows[i]
                else:

                    def build(_):
                        return job, {"role": role, "seal": digest(freeze)}, None

                    row = proof.run(
                        label, build, rt, plan["budget"]["seconds"] - proof.spent, plan, "confirm"
                    )
                expected = original.rows[seal["count"] + i]
                check("error" not in row and row["id"] == label, "failed cold job " + label)
                check(
                    math.isclose(expected["score"], row["score"], abs_tol=1e-6, rel_tol=1e-6),
                    "independent run differs " + label,
                )
        finally:
            rt.close()
        check(len(proof.rows) == len(original.rows) - seal["count"], "cold evidence length")
        for actual, expected in zip(proof.rows, original.rows[seal["count"] :]):
            for k in (
                "seed",
                "recipe",
                "start",
                "end",
                "split",
                "role",
                "seal",
                "device",
                "threads",
            ):
                check(actual[k] == expected[k], "cold job mismatch " + k)
        verdict = decision(plan, paired_rows(proof.rows))
        check(verdict["verdict"] == saved["verdict"], "independent verdict differs")
        report = {
            "campaign": campaign,
            "verdict": verdict["verdict"],
            "checked": len(proof.rows),
            "recomputed_head": proof.head,
            "original_head": original.head,
            "wall_s": proof.spent,
            "max_error": max(
                abs(x["score"] - y["score"])
                for x, y in zip(proof.rows, original.rows[seal["count"] :])
            ),
        }
        atomic(out / "readback.json", report)
        return report
