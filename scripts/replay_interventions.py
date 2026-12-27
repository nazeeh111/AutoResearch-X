"""Run the unmodified intervention diagnostic with the exact controller it sealed."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import check, digest  # noqa: E402

REVISION = "f4e978b580175aeec3b52deb44ab2bf50535b9d4"
SOURCES = "549e0dc45dd0206fa3f90d4722fa87aabe0c541f6b0ae406b014a74742413d00"


def snapshot():
    """Recover the original study in shallow clones and offline source checkouts."""
    with ZipFile(ROOT / "evidence/interventions/controller.zip") as archive:
        check(archive.comment == REVISION.encode("ascii"), "wrong simulation revision")
        names = archive.namelist()
        check(len(names) == len(set(names)), "duplicate controller member")
        blobs = {name: archive.read(name) for name in names if not name.endswith("/")}
    check(blobs.pop("LICENSE", None) == (ROOT / "LICENSE").read_bytes(), "license mismatch")
    check(
        digest({k: digest(v) for k, v in blobs.items()}) == SOURCES,
        "diagnostic source digest changed",
    )
    return blobs


def restore(blobs, folder):
    for name, src in blobs.items():
        check(
            re.fullmatch(
                r"(?:arx/\w+\.py|scripts/interventions\.py|examples/simulator/(?:recipe|plan)\.json)",
                name,
            ),
            "unexpected source path",
        )
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as fp:
            fp.write(src)


def replay(folder):
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="sim-replay-", dir=work, ignore_cleanup_errors=True
    ) as scratch:
        path = Path(scratch)
        restore(snapshot(), path)
        freeze = json.loads((folder / "freeze.json").read_bytes())
        check(
            freeze["spec"]["experiment"]
            == digest((path / "scripts/interventions.py").read_bytes()),
            "wrong simulation program",
        )
        print("Replaying 64 sealed simulation blocks from", REVISION, flush=True)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-u",
                "scripts/interventions.py",
                str(folder.resolve()),
                "--blocks",
                "64",
                "--seed",
                "177044",
                "--verify",
            ],
            cwd=path,
            check=True,
        )


if __name__ == "__main__":
    replay(ROOT / "evidence/interventions")
