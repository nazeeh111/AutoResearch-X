"""Recheck the released edits with the actual example program on every paired stream."""

import runpy
import subprocess
from pathlib import Path

from arx.campaign import replay_exchange
from arx.common import read
from arx.literals import replace
from examples.packing.evaluate import excess, stream

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "study/results/packing"


def test_apply_released_diffs_and_repeat_all_confirmed_streams(tmp_path):
    report = replay_exchange(RECORD)
    header = read(RECORD / "exchange.json")
    scope = header["plan"]["scope"]
    base = header["base"]
    source = ROOT / scope["file"]
    # Only the bundled packer is executable. Verify each patched copy against the
    # literal-edit interpreter before running it in the temporary checkout.
    assert base["raw"] == source.read_text()
    output = tmp_path / scope["file"]
    output.parent.mkdir(parents=True)
    for trial in [-1, *report["promoted"]]:
        output.write_bytes(source.read_bytes())
        if trial >= 0:
            patch = RECORD / "patches" / f"trial-{trial}.patch"
            subprocess.run(["git", "apply", patch], cwd=tmp_path, check=True)
            recipe = header["proposals"][trial]["recipe"]
            assert output.read_text() == replace(source.read_text(), scope["fields"], recipe)
        pack = runpy.run_path(str(output))["pack"]
        jobs = read(RECORD / "traces" / f"confirm-{trial}.json")["rows"]
        assert len(jobs) == 10
        for row in jobs:
            assert (row["start"], row["end"]) == (0, 48)
            count = 0
            for j in range(row["end"]):
                items = stream(row["seed"], row["split"], j)
                count += excess(items, pack(items))
            assert row["score"] == count / 48
