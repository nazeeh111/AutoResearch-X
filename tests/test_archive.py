"""Regression for different archive parents when only random migration IDs changed."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from arx.common import read
from arx.population import OrderedMembers
from arx.provenance import V1, V2, engine

ROOT = Path(__file__).resolve().parents[1]


def test_membership_order_survives_removal_and_copy():
    items = OrderedMembers(["s007", "s002", "s007", "s000"])
    assert list(items) == ["s007", "s002", "s000"]
    items.remove("s002")
    items.add("s002")
    duplicate = items.copy()
    duplicate.intersection_update({"s002", "s007"})
    assert list(items) == ["s007", "s000", "s002"]
    assert list(duplicate) == ["s007", "s002"]
    assert list(items - {"s000"}) == ["s007", "s002"]


def test_only_known_legacy_measurements_open():
    h = read(ROOT / "evidence/dispatch/study.json")
    assert engine(h, cold=True)["reader"] == "compatible"
    assert h["source"] == V2
    for version, key in ((1, V2), (2, V1), (3, V2)):
        with pytest.raises(ValueError):
            engine(dict(h, schema=version, source=key))


def test_pinned_real_archive_repeatability():
    if not (ROOT / "work/population/openevolve/database.py").is_file():
        pytest.skip("install the compare extra and run scripts/prepare.py archive")
    pytest.importorskip("dacite")
    code = """
from arx.common import read, seed_of
from arx.policy import population
from arx.population import verify_population
from pathlib import Path
folder=Path("work/population")
verify_population(folder)
root=Path("evidence/repair")
header=read(root/"study.json")
rows=read(root/"traces/r001-openevolve.json")["rows"][:8]
seed=seed_of(header["seed"],"search",1)
for i in range(16):
    parent,examples=population(rows,header["plan"],seed,folder)
    print(parent,*examples)
"""
    readings = []
    for key in ("0", "126"):
        env = {**os.environ, "PYTHONHASHSEED": key, "OPENBLAS_NUM_THREADS": "1"}
        text = subprocess.check_output(
            [sys.executable, "-B", "-c", code], cwd=ROOT, env=env, text=True
        )
        readings.extend(text.splitlines())
    assert len(readings) == 32 and len(set(readings)) == 1
