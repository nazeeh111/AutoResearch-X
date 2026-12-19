"""Exercise the real stdio worker behind a local stand-in for SSH transport."""

import os
import shlex
import sys
from pathlib import Path

from test_protocol import project  # noqa: F401

from arx import replay, run
from arx.common import digest, read


def test_ssh_transport_contract_and_worker_phase(project, monkeypatch):  # noqa: F811
    plan, repo, destination = project
    plan["protocol"]["history"] = 1
    endpoint = "example.invalid"
    root = Path(__file__).resolve().parents[1]
    launcher = destination.parent / "ssh"
    proof = destination.parent / "phases"
    # This executable exercises the real request loop in another process.
    # It verifies the exact local command. It never opens a network connection.
    launcher.write_text(
        "#!/bin/sh\nset -eu\n"
        'test "$#" -eq 11\n'
        'test "$1 $2 $3 $4 $5 $6" = "-T -o BatchMode=yes -o StrictHostKeyChecking=yes --"\n'
        f'test "$7 $8 $9 ${{10}}" = "{endpoint} arx worker --phase"\n'
        f'printf "%s\\n" "${{11}}" >> {shlex.quote(str(proof))}\n'
        f"cd {shlex.quote(str(root))}\n"
        f'exec {shlex.quote(sys.executable)} -B -m arx worker --phase "${{11}}"\n'
    )
    launcher.chmod(0o700)
    monkeypatch.setenv("PATH", str(launcher.parent) + os.pathsep + os.environ["PATH"])
    outcome = run(plan, repo, destination, options={"ssh": endpoint})
    assert outcome == replay(destination)
    assert "settings" in outcome["r000-arx"]
    assert proof.read_text().splitlines() == ["search", "search", "confirm"]
    header = read(destination / "study.json")
    assert header["runtime"]["ssh"] == digest(endpoint)
    assert endpoint not in str(header)
