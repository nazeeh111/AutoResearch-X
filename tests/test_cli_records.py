"""Replay the two application exercises without shipping private training directories."""

from pathlib import Path

import pytest

from arx import confirmation_queue, next_action
from arx.campaign import draw, proposals
from arx.common import digest, read, seed_of
from arx.contract import gain, patch
from study.recheck import compare

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("key,example", [("byte", "nanochat"), ("rtl", "rtl")])
def test_public_decisions_and_checks(key, example):
    folder = ROOT / "study/results" / key
    archive = read(folder / "frozen.json")
    header, sealed = archive["header"], archive["freeze"]
    plan = read(ROOT / "examples" / example / "exchange.json")
    assert header["plan"] == plan and sealed["source"] == digest(header)
    assert header["base"]["raw"] == (ROOT / plan["scope"]["file"]).read_text()
    assert proposals(plan, header["base"]["recipe"], 48, 17, None) == header["proposals"]
    action = next_action(sealed["history"], direction="min")
    assert digest(action) == digest(sealed["action"])
    audit = draw(action, header["seed"])
    assert audit == sealed["audit"]
    original = [*action["selected"][:-1], audit["chosen"]]
    assert original == sealed["selected"]
    order = original.copy()
    for event in reversed(action["events"]):
        order.extend(i for i in event["ranked"] if i not in order)
    assert order == sealed["priority"] and sorted(order) == list(range(48))

    data = read(folder / "recheck.json")
    verdict = data["verdict"]
    assert verdict["freeze"] == digest(sealed)
    rows = data["checkpoints"]
    pairs = [(s, seed_of(17, "race", s, j)) for j in range(5) for s in ("final", "transfer")]
    assert [(r["split"], r["seed"]) for r in rows[:10]] == pairs
    assert all(r["trial"] == -1 for r in rows[:10])
    assert all(r["end"] == 48 * plan["protocol"]["quantum"] for r in rows)
    assert max(abs(r["score"] - r["reference"]) for r in rows) == data["max_error"] < 2e-5
    stream = iter(rows[10:])

    def passes(i, j):
        row = next(stream)
        assert row["trial"] == i and (row["split"], row["seed"]) == pairs[j]
        return gain(plan, rows[j]["reference"], row["reference"]) > plan["objective"]["margin"]

    queue = confirmation_queue(order, len(original), range(10), passes)
    assert next(stream, None) is None
    assert verdict["queue"] == {k: queue[k] for k in verdict["queue"]}
    assert compare(rows, plan, queue["started"]) == queue["survivors"] == verdict["promoted"]
    assert verdict["selected"] == next(iter(queue["survivors"]), -1)
    assert sum(x["training_units"] for x in data["costs"].values()) == verdict["units"] == 3542
    assert len(rows) == data["costs"]["confirm"]["jobs"]
    paths = {int(p.stem.split("-")[1]): p for p in (folder / "patches").glob("*.patch")}
    assert set(paths) == set(queue["survivors"])
    for i, path in paths.items():
        assert path.read_text() == patch(plan, header["base"], header["proposals"][i]["recipe"])


def test_one_reversed_pair_invalidates_the_cross_check():
    p = ROOT / "study/results/byte"
    rows = read(p / "recheck.json")["checkpoints"]
    rows[10]["reference"] = rows[0]["reference"]
    with pytest.raises(ValueError, match="reversed paired verdict"):
        compare(rows, read(p / "frozen.json")["header"]["plan"], [18])
