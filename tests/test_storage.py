import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from arx import storage
from arx.common import read
from arx.progress import updates

ROOT = Path(__file__).resolve().parents[1]


def test_checkpoint_volume_planning_uses_measured_payload():
    fixture = ROOT / "evidence/rtl/checkpoints"
    assert {f.stat().st_size for f in fixture.glob("*.safetensors")} == {storage.STATE_BYTES}
    p = read(ROOT / "examples/nanochat/plan.json")
    predicted = storage.checkpoint_space(p, 42)
    assert predicted["states"] == 24 + 42 * (14 + 120)
    assert predicted["estimated_payload_bytes"] == 5652 * storage.STATE_BYTES
    assert storage.checkpoint_space(read(ROOT / "examples/packing/plan.json"), 1) is None
    out = json.loads(
        subprocess.check_output(
            [
                sys.executable,
                "-B",
                "-m",
                "arx",
                "inspect",
                "examples/nanochat/cuda.json",
                "--storage-at",
                ".",
                "--repeats",
                "6",
                "--policies",
                "all",
            ],
            cwd=ROOT,
        )
    )
    assert out["checkpoint_storage"]["states"] == predicted["states"]


def test_follow_warning_can_change_without_a_new_job(monkeypatch, tmp_path):
    from arx.common import encode

    data = {
        "plan": read(ROOT / "examples/nanochat/plan.json"),
        "verified": False,
        "freeze": "locked",
        "history": [{}] * 24,
        "repeats": 1,
        "prior": {"wall_s": 1},
        "commit": "1" * 40,
        "model": "local",
        "campaigns": [
            {
                "name": "r000-arx",
                "decision": None,
                "candidate": "s002",
                "seal": "abc",
                "cost": {"wall_s": 12},
                "rows": [{"phase": "confirm"}],
            },
            {
                "name": "r000-fixed",
                "decision": None,
                "candidate": None,
                "seal": "def",
                "cost": {"wall_s": 20},
                "rows": [{"phase": "search", "error_type": "TimeoutError"}],
            },
        ],
    }
    raw = encode(data).encode()
    monkeypatch.setattr("arx.progress.Snapshot.current", lambda _: ("same", raw, None))
    monkeypatch.setattr("arx.progress.time.sleep", lambda _s: None)
    capacity = iter([1000000000, 1000000000, 0, 0, 1000000000])
    monkeypatch.setattr(
        storage.shutil, "disk_usage", lambda p: SimpleNamespace(free=next(capacity))
    )
    assert storage.remaining_space(data, tmp_path)["states"] == 6 * 19
    live = updates(tmp_path, follow=True)
    assert "LOW SPACE" not in next(live)
    assert "LOW SPACE" in next(live)
    assert "LOW SPACE" not in next(live)
    assert not list(tmp_path.iterdir())


def test_failed_trial_with_no_training_token_report_is_not_counted_as_zero():
    from arx.dashboard import summary
    from arx.progress import present

    data = summary(ROOT / "evidence/followup")
    failed = present(data, "r000-arx", "transfer-04-candidate")
    assert "unknown training tokens" in failed and "TimeoutError" in failed
    assert "unknown proposal tokens" in present(data, "r000-fixed", "s011")
