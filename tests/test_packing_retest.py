"""Apply only the verified literal edits to isolated copies and compare all placements."""

import runpy
import shutil
import subprocess
from pathlib import Path

from arx.common import read, seed_of
from examples.packing.evaluate import place, stream
from examples.packing.retest import run

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "study/results/rescue/packing"


def test_sealed_packing_recovery_and_deployment(tmp_path):
    report = run(PROOF, verify=True)
    assert report["state"] == "complete" and report["unresolved"] == 0
    assert report["qualified"] == ["12", "6"] and report["used"] == 32
    rows = read(PROOF / "screen.json")["recipes"]
    source = Path("examples/packing/program.py")
    for name in report["qualified"]:
        copy = tmp_path / name
        dst = copy / source
        dst.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / source, dst)
        # run(verify=True) has checked the patch bytes against the scoped recipe.
        subprocess.run(["git", "apply", str(PROOF / (name + ".patch"))], cwd=copy, check=True)
        pack = runpy.run_path(str(dst))["pack"]
        for label in report["rule"]["checks"]:
            seed = seed_of(report["rule"]["test"], label)
            for i in range(48):
                items = stream(seed, label.split("-")[0], i)
                assert pack(items) == place(rows[int(name)], items)


def test_freeze_resume_and_recompute(tmp_path):
    first = run(tmp_path, freeze_only=True)
    assert not (tmp_path / "baseline.json").exists()
    done = run(tmp_path)
    assert done["seal"] == first["seal"]
    assert done["used"] <= 73
    assert run(tmp_path, verify=True) == run(tmp_path) == done


def test_resume_fails_before_scoring_on_stale_baseline(tmp_path):
    import pytest

    from arx.common import atomic

    frozen = run(tmp_path, freeze_only=True)
    atomic(tmp_path / "baseline.json", {label: 10 for label in frozen["rule"]["checks"]})
    with pytest.raises(ValueError, match="changed baseline"):
        run(tmp_path)
    assert read(tmp_path / "audit/audit.json")["receipts"] == []
    assert not (tmp_path / "verdict.json").exists() and not list(tmp_path.glob("*.patch"))


def test_pending_receipt_must_recompute_before_commit(tmp_path):
    import pytest

    from arx.common import atomic, digest
    from arx.rescue_cli import replay

    saved = read(PROOF / "audit/audit.json")
    plan = saved["plan"]
    prefix = dict(plan=plan, receipts=[], head=digest(plan))
    for measurement in saved["receipts"][:15]:
        replay(prefix, measurement)
    store = tmp_path / "audit/audit.json"
    atomic(store, prefix)
    pending = saved["receipts"][15]
    cache = tmp_path / (pending["ticket"] + ".json")
    atomic(cache, {**pending, "candidate": pending["candidate"] + 0.125})
    with pytest.raises(ValueError, match="changed receipt"):
        run(tmp_path)
    assert read(store) == prefix
    assert not (tmp_path / "verdict.json").exists() and not list(tmp_path.glob("*.patch"))
    atomic(cache, pending)
    assert run(tmp_path) == read(PROOF / "verdict.json")
