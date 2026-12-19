import json
import subprocess
import sys
from pathlib import Path

from arx.common import digest, read, source_id

ROOT = Path(__file__).resolve().parents[1]


def show(*args, ok=True):
    proc = subprocess.run(
        [sys.executable, "-B", "scripts/suite.py", "--plan-only", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert (proc.returncode == 0) == ok, proc.stderr
    return json.loads(proc.stdout) if ok else proc.stderr


def test_only_registered_byte_sensitivity_and_worker_choices_are_added():
    normal = show()
    assert len(normal["panels"]) == 8
    assert sum(r["campaigns"] for r in normal["panels"].values()) == 235
    alternative = show("--with-followup", "--byte-workers", "3")
    assert alternative["order"] == [*normal["order"], "followup"]
    methods = alternative["panels"]
    assert methods["bytes"]["workers"] == 3
    assert methods["bytes"]["scheduler"] == digest(
        (ROOT / "scripts/confirm_blocks.py").read_bytes()
    )
    assert methods["followup"]["controller"] == source_id()
    expected = read(ROOT / "evidence/followup-plan.json")["additional_panel"]
    assert methods["followup"]["seed"] == expected["seed"]
    assert methods["followup"]["plan"] == expected["plan_sha256"]
    assert methods["followup"]["campaigns"] == 7
    assert methods["followup"]["confirmation_jobs"] == 140
    assert "include the primary bytes" in show("dispatch", "--with-followup", ok=False)
    assert "one to six" in show("bytes", "--byte-workers", "7", ok=False)
