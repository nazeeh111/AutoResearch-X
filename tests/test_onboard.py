import json
import random
import subprocess
import sys
from pathlib import Path

import pytest
from test_protocol import project  # noqa: F401

from arx import calibrate, create_plan, probe, replay, run
from arx.common import read
from examples.packing import evaluate, program

ROOT = Path(__file__).resolve().parents[1]


def test_plan_checks_git_blob_and_never_overwrites(project):  # noqa: F811
    plan, repo, out = project
    fields = plan["scope"]["fields"]
    args = dict(name="Discovery", metric="score", direction="max", target=10)
    custom = create_plan(repo, "recipe.json", fields, **args)
    assert custom["evaluator"] == "external"
    assert custom["budget"]["reserve_seconds"] == 360
    with pytest.raises(ValueError):
        create_plan(repo, "recipe.json", {"unrelated": [1, 2]}, **args)
    path = out / "plan.json"
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "arx",
        "init",
        "--repo",
        str(repo),
        "--file",
        "recipe.json",
        "--field",
        "speed=" + json.dumps(fields["speed"]),
        "--name",
        "Example",
        "--metric",
        "value",
        "--target",
        "1",
        "--direction",
        "min",
        "--out",
        str(path),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    assert read(path)["scope"]["fields"] == {"speed": fields["speed"]}
    saved = path.read_bytes()
    assert subprocess.run(cmd, cwd=ROOT).returncode == 2
    assert saved == path.read_bytes()


def test_probe_declines_restart_disagreement(project):  # noqa: F811
    plan, repo, _ = project
    plan["evaluator"] = "external"
    worker = repo.parent / "bad.py"
    worker.write_text(
        'import json, sys\nfor line in sys.stdin:\n j=json.loads(line)\n assert j["split"]=="dev"\n print(json.dumps({"score":j["end"]-j["start"]}),flush=True)\n'
    )
    with pytest.raises(ValueError, match="continuation"):
        probe(plan, repo, options={"evaluator": worker})


def test_calibrate_development_only_and_reuse(project):  # noqa: F811
    plan, repo, out = project
    pilot = out.parent / "pilot"
    receipt = calibrate(plan, repo, pilot, seed=123)
    assert receipt["jobs"] == 6 and receipt == calibrate(plan, repo, pilot, seed=123)
    assert not (pilot / "freeze.json").exists()
    assert [e.name for e in (pilot / "traces").iterdir()] == ["history.json"]
    with pytest.raises(ValueError):
        calibrate(plan, repo, pilot, seed=124)
    outcome = run(plan, repo, out, options={"prior": pilot}, seed=419)
    assert replay(out) == outcome
    assert read(out / "study.json")["reuse"]["origin"] == receipt["study"]
    assert probe(plan, repo)["units"] == 5 * plan["protocol"]["quantum"]


def test_priority_language_agrees_with_independent_interpreter(monkeypatch):
    fields = read(ROOT / "examples/packing/plan.json")["scope"]["fields"]
    rng = random.Random(5301)
    for i in range(256):
        recipe = {key: rng.choice(values) for key, values in fields.items()}
        for name, value in recipe.items():
            monkeypatch.setattr(program, name, value)
        items = evaluate.stream(350, "dev", i) + [1, 99, 100, 3]
        expected = program.pack(items)
        assert expected == evaluate.place(recipe, items)
        assert evaluate.excess(items, expected) >= 0


@pytest.mark.parametrize("bins", [[0, 0], [0, 1, 2], [1, 0], [-1, 0], [True, 0], [0]])
def test_bad_assignments_declined(bins):
    with pytest.raises(ValueError):
        evaluate.excess([70, 45], bins)
