import pytest

pytest.importorskip("torch")
pytest.importorskip("safetensors")
from pathlib import Path

from arx.common import read
from arx.tasks import evaluate
from arx.training import rtl_sequence, trace_words


def test_disjoint_truth_functions():
    ids = [i for split in ("train", "dev", "final", "transfer") for i in trace_words(split)]
    assert sorted(ids) == list(range(256))
    assert rtl_sequence(3, range(8)).endswith(b"00000011")


def test_interruption_exactly_restores_optimizer():
    base = read(Path(__file__).resolve().parents[1] / "examples/rtl/recipe.json")
    job = dict(
        task="trace-rtl",
        device="cpu",
        threads=1,
        recipe=base,
        start=0,
        end=4,
        split="dev",
        seed=2,
        quantum=2,
        horizon=6,
    )
    receipts = []
    actual, state = evaluate(job, ".", callback=lambda *args: receipts.append(args))
    step, saved, *_ = receipts[0]
    resumed, again = evaluate(dict(job, start=step), ".", saved)
    assert state == again
    assert actual["score"] == resumed["score"]
    assert actual["score"] == pytest.approx(actual["details"]["trainer_bpb"], abs=2e-5)
