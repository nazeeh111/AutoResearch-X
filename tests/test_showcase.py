"""Check the two real decisions used on the front page."""

from copy import deepcopy

import pytest

from study.showcase import EXAMPLES, inspect, read_examples


def test_replay_both_real_reversals_and_detect_edits():
    cases, results = read_examples()
    counts = []
    for key, (_, trial) in EXAMPLES.items():
        paths, cut, gain = inspect(key, cases[key], results[key], trial)
        counts.append(([len(p["wins"]) for p in paths], cut))
        assert gain > 0.01
        corrupted = deepcopy(results[key])
        corrupted["fits"][str(trial)][-1]["reference"] += 0.02
        with pytest.raises(ValueError, match="loss"):
            inspect(key, cases[key], corrupted, trial)
    assert counts == [([0, 1], 10), ([3, 2], 20)]
