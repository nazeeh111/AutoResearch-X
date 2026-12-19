import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_protocol import project  # noqa: F401

from arx import replay, run
from arx.common import atomic, read
from arx.study import exclusive

PROJECT = Path(__file__).resolve().parents[1]


def invoke(folder, count=2, flags=(), ok=True):
    args = [
        sys.executable,
        "-B",
        str(PROJECT / "scripts/confirm_blocks.py"),
        str(folder),
        "--workers",
        str(count),
        *flags,
    ]
    proc = subprocess.run(args, capture_output=True, text=True, cwd=PROJECT, timeout=240)
    assert (proc.returncode == 0) == ok, proc.stderr
    return proc


@pytest.mark.skipif((os.cpu_count() or 1) < 2, reason="two CPU lanes")
def test_frozen_blocks_equal_sequential_and_check_before_resume(project):  # noqa: F811
    plan, repo, out = project
    plan["protocol"]["history"] = 0
    plan["budget"].update(seconds=300, reserve_seconds=240)
    plan["budget"]["search"] = 2
    invoke(out, ok=False)
    run(plan, repo, out, repeats=2, freeze_only=True)
    other = out.parent / "reference"
    shutil.copytree(out, other)
    invoke(out, count=3, ok=False)
    with exclusive(out):
        invoke(out, ok=False)
    invoke(out, flags=["--preflight"])
    assert not (out / "decisions.json").exists()
    assert not (out / "blocks.json").exists()
    invoke(out)
    before = read(out / "decisions.json")
    assert replay(out) == before
    same = run(plan, repo, other, repeats=2)
    for arm in same:
        assert before[arm]["settings"] == same[arm]["settings"]
        assert before[arm]["verdict"] == same[arm]["verdict"]
    assert read(out / "blocks.json")["lanes"] == [[0], [1]]
    assert "No work repeated" in invoke(out).stdout
    assert before == read(out / "decisions.json")
    invoke(out, count=1, ok=False)
    altered = read(out / "freeze.json")
    altered["campaigns"]["r000-arx"]["candidate"] = "s099"
    atomic(out / "freeze.json", altered)
    invoke(out, ok=False)
