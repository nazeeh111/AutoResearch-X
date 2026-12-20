from pathlib import Path

import pytest

from scripts import reference_forward as decoder
from scripts.score_archives import TOLERANCE, compare, entries

ROOT = Path(__file__).resolve().parents[1]


def test_reference_checks_real_rtl_predictions_and_all_gates():
    np = pytest.importorskip("numpy")
    pytest.importorskip("safetensors.numpy")
    jobs, _ = entries("rtl")
    key, seed, split, activation, value, num = jobs["r000-arx/final-00-candidate"]
    state = (ROOT / "evidence/rtl/checkpoints" / (key + ".safetensors")).read_bytes()
    r = decoder.evaluate(state, "rtl", seed, split, activation, None)
    assert r["targets"] == num and np.abs(r["loss"] - value) < TOLERANCE
    scores = {k: {"loss": x[-2], "targets": x[-1]} for k, x in jobs.items()}
    assert compare("rtl", jobs, scores)["decisions"] == 8
    scores["r000-arx/final-00-candidate"]["loss"] += 0.0001
    with pytest.raises(ValueError, match="reduction differs"):
        compare("rtl", jobs, scores)


def test_numpy_model_cannot_see_the_next_token():
    np = pytest.importorskip("numpy")
    new = np.random.default_rng(123).standard_normal
    layers = {
        "embedding.weight": new((256, 16)),
        "head.weight": new((256, 16)),
        "layers.0.qkv.weight": new((48, 16)),
        "layers.0.projection.weight": new((16, 16)),
        "layers.0.up.weight": new((48, 16)),
        "layers.0.down.weight": new((16, 48)),
    }
    x = np.array([[12, 34, 78, 11, 78], [12, 34, 78, 99, 44]])
    for activation in ["silu", "relu2"]:
        result = decoder.logits(layers, x, activation, 1)
        np.testing.assert_allclose(result[0, :3], result[1, :3], rtol=0, atol=1e-12)
        assert not np.allclose(result[0, 3:], result[1, 3:])


def test_no_development_inputs_accepted():
    pytest.importorskip("numpy")
    with pytest.raises(ValueError, match="terminal"):
        decoder.examples("bytes", 11, "dev", b"")
