from collections import Counter
from pathlib import Path

import pytest

from arx.common import read
from scripts.checkpoints import jobs
from scripts.partials import bind, verify

E = Path(__file__).resolve().parents[1] / "evidence"


def test_completed_roles_and_unfinished_jobs_are_not_interchangeable():
    panel = E / "followup"
    state = read(panel / "decisions.json")
    assert [k for k, v in state.items() if v["verdict"] == "promote"] == [
        "r000-greedy",
        "r000-memory",
    ]
    _, groups = jobs(panel, checked=True)
    counts = Counter(k for entries in groups.values() for k, _ in entries)
    assert counts == {"r000-arx": 19, "r000-openevolve": 19, "r000-greedy": 20, "r000-memory": 20}
    assert all(
        r["start"] == 0 and r["end"] == 192 and "score" in r
        for entries in groups.values()
        for _, r in entries
    )
    amounts = verify("followup", panel)
    assert amounts == {"r000-openevolve": 40960, "r000-arx": 40960}
    for name in amounts:
        folder = E / "partial-work/followup" / name
        receipt = read(folder / "progress.json")
        raw = (folder / "partial.safetensors").read_bytes()
        assert receipt["partial"]["checkpoint"] not in groups
        assert name in state and "settings" not in state[name] and not state[name]["target_met"]
        with pytest.raises(ValueError, match="tensor mismatch"):
            bind("followup", panel, name, receipt["partial"], raw[:-1])
        with pytest.raises(ValueError, match="partial cost"):
            bind("followup", panel, name, {**receipt["partial"], "training_s": 0}, raw)
