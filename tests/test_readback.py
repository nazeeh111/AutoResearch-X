from unittest.mock import patch

import pytest
from test_protocol import project  # noqa: F401

from arx import recompute, run, verify_recheck
from arx.common import atomic, digest, read
from arx.ledger import chain


def test_altered_recheck_cannot_resume_or_verify(project):  # noqa: F811
    plan, repo, root = project
    run(plan, repo, root)
    path = root.parent / "recheck"
    name = "r000-arx"
    result = recompute(root, name, path)
    assert result["checked"] == result["exact_scores"] == 20
    assert result["max_curve_error"] == 0 and result["exact_checkpoints"] == 0
    with patch("arx.worker.Runtime.execute", side_effect=AssertionError):
        assert verify_recheck(root, name, path) == result == recompute(root, name, path)
        with pytest.raises(ValueError, match="separate"):
            recompute(root, name, root)
        report = path / "readback.json"
        atomic(report, dict(result, max_error=0.1))
        with pytest.raises(ValueError, match="readback"):
            verify_recheck(root, name, path)
        with pytest.raises(ValueError, match="readback"):
            recompute(root, name, path)
        report.unlink()
        t = path / "traces" / (name + ".json")
        log = read(t)
        log["rows"] = log["rows"][:2]
        log["rows"][1]["seed"] += 2
        origin = digest([result["original_head"], result["freeze_sha256"]])
        log["head"] = chain(digest([name, origin]), log["rows"])
        atomic(t, log)
        with pytest.raises(ValueError, match="seed"):
            recompute(root, name, path)
