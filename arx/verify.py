"""Cold reconstruction from the input recipe and recorded seeds, independent of candidate jobs."""

import math
from pathlib import Path

from .audit import check_job, cost_check, replay, same
from .common import atomic, check, digest, read
from .contract import NEURAL, decision
from .ledger import Ledger
from .metrics import spend
from .provenance import engine
from .study import campaign_names, exclusive, paired_jobs, paired_rows
from .worker import Runtime, runtime_identity


class _Recheck:
    def __init__(self, root, campaign, out):
        root = Path(root)
        self.campaign = campaign
        self.saved = replay(root, campaign)[campaign]
        self.header = read(root / "study.json")
        self.plan = self.header["plan"]
        freeze = read(root / "freeze.json")
        self.freeze_digest = digest(freeze)
        seal = freeze["campaigns"][campaign]
        check("settings" in self.saved and seal["candidate"], "no complete decision to retrain")
        repeat = next(i for key, i, _ in campaign_names(self.header) if key == campaign)
        self.original = Ledger(root, campaign, digest(self.header))
        self.expected = self.original.rows[seal["count"] :]
        self.jobs = list(paired_jobs(self.header, repeat, seal["recipe"]))
        origin = digest([self.original.head, self.freeze_digest])
        self.proof = Ledger(out, campaign, origin)
        self.report = Path(out) / "readback.json"
        check(len(self.proof.rows) <= len(self.jobs), "extra cold jobs")
        # Reject an inconsistent prefix before scheduling another job on resume.
        for i, row in enumerate(self.proof.rows):
            self.check_row(i, row)

    def check_row(self, i, row):
        label, role, job = self.jobs[i]
        check("error" not in row and row["id"] == label, "failed cold job " + label)
        check(row["phase"] == "confirm" and row["role"] == role, "wrong cold assignment")
        check(row["seal"] == self.freeze_digest, "wrong freeze in cold job")
        check_job(row, job)
        cost_check(row, self.plan)
        check(row["cost"]["calls"] == 0 and row["start"] == 0, "cold job used search state")
        expected = self.expected[i]
        check(
            math.isclose(expected["score"], row["score"], abs_tol=1e-6, rel_tol=1e-6),
            "independent run differs " + label,
        )
        same([x for x, _ in row["curve"]], [x for x, _ in expected["curve"]], "cold horizon")
        if self.plan["evaluator"] in NEURAL:
            for key in ("targets", "tokens", "parameters"):
                same(row["details"][key], expected["details"][key], "cold " + key)
            if self.plan["evaluator"] == "trace-rtl":
                for key in ("truth_table_accuracy", "exact", "circuits"):
                    same(row["details"][key], expected["details"][key], "cold " + key)
            if self.proof.folder.is_dir():
                self.proof.blob(row["checkpoint"])

    def finish(self, *, write):
        rows = self.proof.rows
        check(len(rows) == len(self.expected) == len(self.jobs), "cold evidence length")
        check(self.proof.spent <= self.plan["budget"]["seconds"], "cold budget exceeded")
        verdict = decision(self.plan, paired_rows(rows))
        for field in ("verdict", "target_met"):
            same(verdict[field], self.saved[field], "independent " + field)
        matched = list(zip(rows, self.expected, strict=True))
        report = {
            "campaign": self.campaign,
            "verdict": verdict["verdict"],
            "target_met": verdict["target_met"],
            "checked": len(rows),
            "recomputed_head": self.proof.head,
            "original_head": self.original.head,
            "input_commit": self.header["base"]["commit"],
            "freeze_sha256": self.freeze_digest,
            "wall_s": self.proof.spent,
            "cost": spend(rows),
            "max_error": max(abs(x["score"] - y["score"]) for x, y in matched),
            "max_curve_error": max(
                abs(u - v)
                for x, y in matched
                for (_, u), (_, v) in zip(x["curve"], y["curve"], strict=True)
            ),
            "exact_scores": sum(x["score"] == y["score"] for x, y in matched),
            "exact_checkpoints": sum(
                x["checkpoint"] == y["checkpoint"]
                for x, y in matched
                if y["checkpoint"] is not None
            ),
        }
        if write and not self.report.exists():
            atomic(self.report, report)
        same(read(self.report), report, "cold readback")
        return report


def verify_recheck(root, campaign, out):
    """Check both full ledgers and the published cold summary, without importing a trainer."""
    return _Recheck(root, campaign, out).finish(write=False)


def recompute(root, campaign, out, options=None):
    """Rerun every pair for one frozen campaign. No saved model state is required."""
    options = options or {}
    out = Path(out)
    with exclusive(out):
        check(not (out / "study.json").exists(), "use a separate output for the cold run")
        existing = list((out / "traces").glob("*.json"))
        check(all(p.name == campaign + ".json" for p in existing), "different cold campaign here")
        run = _Recheck(root, campaign, out)
        if run.report.exists():
            return run.finish(write=False)
        engine(run.header, cold=True)
        check(
            runtime_identity(options).get("evaluator") == run.header["runtime"].get("evaluator"),
            "different evaluator",
        )
        rt = Runtime("confirm", options)
        try:
            for i in range(len(run.proof.rows), len(run.jobs)):
                label, role, job = run.jobs[i]

                def build(_):
                    return job, {"role": role, "seal": run.freeze_digest}, None

                row = run.proof.run(
                    label,
                    build,
                    rt,
                    run.plan["budget"]["seconds"] - run.proof.spent,
                    run.plan,
                    "confirm",
                )
                run.check_row(i, row)
        finally:
            rt.close()
        return run.finish(write=True)
