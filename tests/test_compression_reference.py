import copy
from pathlib import Path

import pytest

from arx.common import read
from scripts.compression_reference import audit, blocks, byte_count, summarize


def test_reference_reads_same_chunks_and_rejects_an_altered_byte_total():
    p = Path(__file__).resolve().parents[1] / "evidence/compression"
    h = read(p / "study.json")
    outcomes = read(p / "decisions.json")
    rows = {
        name: [r for r in read(p / f"traces/{name}.json")["rows"] if r["phase"] == "confirm"]
        for name in outcomes
    }
    result = audit(verify=True, checked=True)
    assert result["jobs"] == 420
    assert result["summary"]["default"]["beats_reference_every_pair"] == 0
    assert result["summary"]["level9"]["beats_reference_on_average"] == 0
    tampered = copy.deepcopy(result["counts"])
    tampered["repeated_output_bytes"]["r000-arx"]["transfer-00-baseline"] += 1
    with pytest.raises(ValueError, match="different compression measurement"):
        summarize(h, rows, outcomes, tampered)


def test_byte_reference_matches_explicit_level_with_standard_window():
    text = bytes(range(256)) * 24
    parts = blocks(text, "transfer", 32)
    assert parts == blocks(text, "transfer", 32) and len(parts) == 96
    assert len(parts[0]) == 512 and len(blocks(text, "final", 32)[0]) == 4096
    assert byte_count(parts, "level9") == byte_count(
        parts, {"level": 9, "memory": 8, "strategy": 0, "window": 15}
    )
