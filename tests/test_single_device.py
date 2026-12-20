import json
from pathlib import Path

from arx.contract import validate
from arx.study import assignment

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/nanochat"


def test_single_device_variant_is_bound_to_the_same_evaluator_and_limits():
    cpu = json.loads((EXAMPLE / "plan.json").read_text())
    gpu = json.loads((EXAMPLE / "cuda.json").read_text())
    recipe = json.loads((EXAMPLE / "recipe.json").read_text())
    validate(gpu, recipe)
    assert gpu == {**cpu, "hardware": {"device": "cuda", "threads": 1}}
    row = assignment({"plan": gpu, "base": {"recipe": recipe}}, recipe, 7, 6, "transfer")
    assert row["device"] == "cuda" and row["start"] == 0 and row["end"] == 192
    assert row["task"] == "nanochat" and row["split"] == "transfer"
