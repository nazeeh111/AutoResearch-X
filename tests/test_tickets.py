import json
from pathlib import Path

import pytest

from arx import Observation, next_action, race
from arx.tickets import default_model


def test_batch_and_direct_call_agree_on_every_purchased_prefix():
    model = default_model()
    assert model == json.loads((Path(__file__).parents[1] / "study/models/fresh.json").read_text())
    history = []

    def loss(i, t):
        return (i % 6) / (t + 1) + i / 1000

    while True:
        step = next_action(history, direction="min")
        if step["action"] == "freeze":
            break
        results = []
        for job in step["requests"]:
            i = job["trial"]
            values = [loss(i, t) for t in range(job["start"], job["until"])]
            results.append({"trial": i, "values": values})
        history.append({"ticket": step["ticket"], "results": results})
    result = race(model, lambda i, s, t: Observation(tuple(-loss(i, j) for j in range(t)), t))
    assert result["seal"] == step["seal"]
    assert step["reserve"] == 240 * len(step["selected"])
    with pytest.raises(ValueError, match="ticket"):
        next_action(history, direction="max")
    with pytest.raises(ValueError, match="after freeze"):
        next_action(history + [history[-1]], direction="min")


def test_receipt_order_nan_and_unpaid_values():
    ticket = next_action([])["ticket"]
    batch = {"ticket": ticket, "results": [{"trial": i, "values": [0]} for i in range(48)]}
    for wrong in (
        {"trial": 1, "values": [0]},
        {"trial": 0, "values": [0, 0]},
        {"trial": 0, "values": [float("nan")]},
        {"trial": 0, "values": [0], "answer": 1},
    ):
        batch["results"][0] = wrong
        with pytest.raises(ValueError):
            next_action([batch])
