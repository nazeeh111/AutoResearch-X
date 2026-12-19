import subprocess
import sys
from pathlib import Path

import pytest
from test_protocol import project  # noqa: F401

from arx import run
from arx.dashboard import summary
from arx.progress import present, updates

BASE = Path(__file__).resolve().parents[1]
SHOP = BASE / "evidence/dispatch"


def test_progress_links_the_right_proposal_and_escapes_control_bytes():
    view = summary(SHOP, verified=True)
    trace = present(view, "r000-arx", "final-00-candidate")
    assert "VERIFIED" in trace and "PROMOTE" in trace
    assert "Hypothesis s002" in trace and "+AGING = 0.1" in trace and "7.857143" in trace
    assert "step    24" in trace
    baseline = present(view, "r000-arx", "final-00-baseline")
    assert "Hypothesis" not in baseline and "+AGING" not in baseline
    view["plan"]["name"] = "\033[2Jbad proposal\007"
    rendered = present(view)
    assert "\033" not in rendered and "\007" not in rendered
    with pytest.raises(ValueError, match="unknown campaign"):
        present(view, "r255-other")
    with pytest.raises(ValueError, match="choose a campaign"):
        present(view, job="s003")
    with pytest.raises(ValueError, match="job not recorded"):
        present(view, "r000-arx", "s777")


def test_follow_crosses_freeze_and_stops_at_verified_terminal_state(project):  # noqa: F811
    plan, repo, out = project
    run(plan, repo, out, freeze_only=True)
    stream = updates(out, "r000-arx", follow=True, interval=1)
    before = next(stream)
    assert "FROZEN" in before and "VERIFIED" not in before
    run(plan, repo, out)
    after = next(stream)
    assert "VERIFIED" in after and "arx explain" in after
    with pytest.raises(StopIteration):
        next(stream)


def test_cli_follow_on_finished_study_uses_plain_logs():
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "arx",
        "status",
        "evidence/dispatch",
        "r000-arx",
        "--follow",
        "--job",
        "s002",
    ]
    text = subprocess.check_output(cmd, cwd=BASE, text=True, timeout=90)
    assert "Hypothesis s002" in text and "\033" not in text
    assert "arx explain evidence/dispatch r000-arx" in text
