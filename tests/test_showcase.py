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


def test_a_backup_must_pass_the_last_three_pairs():
    from study.recovery import evidence, read_backup

    items, seals = read_backup()
    path, _, _, gains = evidence(items)
    assert len(set(seals)) == 3 and path["started"][5] == 7 and len(path["jobs"]) == 40
    assert min(gains) > 0.01
    items[-1]["fits"]["7"][2]["reference"] = items[-1]["fits"]["-1"][2]["reference"]
    with pytest.raises(ValueError, match="lost paired"):
        evidence(items)
