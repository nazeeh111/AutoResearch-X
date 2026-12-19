import zipfile

import pytest

from arx.common import digest
from scripts.checkpoints import inspect_zip, score, tensors


def test_checked_tensors_and_standalone_reduction(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    from arx.training import train

    r = {"lr": 0.003, "warmup": 4, "anneal": 0, "activation": "silu", "decay": 0.01, "beta2": 0.99}
    job = dict(
        task="trace-rtl",
        recipe=r,
        start=0,
        end=2,
        seed=42,
        threads=1,
        device="cpu",
        split="dev",
        quantum=2,
        horizon=6,
    )
    metrics, raw = train(job, tmp_path, None, None)
    row = {"id": "example", **job, **metrics}
    tensors(raw, 2)
    with pytest.raises(ValueError, match="horizon"):
        tensors(raw, 3)
    with pytest.raises(ValueError, match="unaccounted"):
        tensors(raw + b"another file", 2)
    with pytest.raises(ValueError, match="unknown"):
        tensors(raw.replace(b'"at"', b'"xx"', 1), 2)
    assert score(raw, row, tmp_path) == pytest.approx(metrics["score"], abs=1e-6)
    archive = tmp_path / "weights.zip"
    contents = {digest(raw): [("trial", row)]}
    with zipfile.ZipFile(archive, "x") as z:
        member = zipfile.ZipInfo("checkpoints/" + digest(raw) + ".safetensors")
        member.external_attr = 0o100644 << 16
        z.writestr(member, raw)
    measured = inspect_zip(archive, contents, tmp_path, rescore=True)
    assert measured["trial/example"] == pytest.approx(row["score"], abs=1e-6)
    with zipfile.ZipFile(archive, "a") as z:
        z.writestr("unexpected", b"removed")
    with pytest.raises(ValueError, match="inventory"):
        inspect_zip(archive, contents, tmp_path, rescore=False)
