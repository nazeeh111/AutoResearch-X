"""Check that native upstream results never turn into confirmed evidence."""

import json

import pytest

from scripts.history import HEADER, LOG, PUBLISHED, summarize


def source(*edits):
    return ("\n".join([HEADER, "baseline\t1.0\t4\tkeep\tprivate detail", *edits]) + "\n").encode()


def test_native_outcomes():
    report = summarize(
        source(
            "abc1467\t0.96\t8.5\tdiscard\tPrivate change",
            "fa7654b\t0.97\t8\tkeep\tLower",
            "dade333\t0\t0\tcrash\tOOM",
            "fadb460\t0.97\t8\tkeep\tSimpler",
        )
    )
    assert report["attempts_after_baseline"] == 4
    assert report["best_val_bpb"] == 0.96 and report["best_attempt"] == 1
    assert report["last_kept_val_bpb"] == 0.97
    assert report["max_reported_memory_gb"] == 8.5
    assert report["crashed"] == report["discarded_below_incumbent"] == 1
    assert report["kept_at_or_above_incumbent"] == 1
    assert report["confirmed_gain"] is None and report["total_cost"] is None
    assert "private" not in json.dumps(report).lower()
    assert "abc1467" not in json.dumps(report)


@pytest.mark.parametrize(
    "line",
    [
        "invalid\t0.5\t2\tkeep\twrong id",
        "aaffe12\t0\t2\tkeep\tmissing score",
        "aaffe12\tNaN\t2\tdiscard\tscore",
        "aaffe12\t1.0\tinf\tkeep\tmemory",
        "aaffe12\t0.8\t2\tcrash\tscored",
        "aaffe12\t0.8\t2\tkeep\textra\tcolumn",
        "aaffe12\t0.8\t2\tpromote\tunverified",
    ],
)
def test_invalid_record(line):
    with pytest.raises(ValueError):
        summarize(source(line))


def test_published_branch():
    doc = json.loads(PUBLISHED.read_bytes())
    report = doc["validation"]
    assert report["sha256"] == LOG
    assert report["kept"] == len(doc["kept_train_only_commits"]) == 22
    assert report["attempts_after_baseline"] == 125
    assert report["usage"] == "validation only"
