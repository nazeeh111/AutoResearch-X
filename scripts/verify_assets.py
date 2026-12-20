"""Check release downloads against the manifest in a trusted Git checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "release/SHA256SUMS"
PANELS = ("bytes", "followup", "novel", "outage", "readout", "rtl")
EXPECTED = {
    "autoresearch_x-0.1.0-py3-none-any.whl",
    "confirmation.pdf",
    "confirmation-source.tar.gz",
    "dashboard.html",
    "demo.mp4",
    "demo.vtt",
    *(f"{panel}-checkpoints.zip" for panel in PANELS),
}


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file for {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory():
    entries = {}
    for line in MANIFEST.read_text("ascii").splitlines():
        key, sep, name = line.partition("  ")
        if (
            not sep
            or not re.fullmatch("[0-9a-f]{64}", key)
            or name not in EXPECTED
            or name in entries
        ):
            raise ValueError("Unexpected release manifest entry")
        entries[name] = key
    if set(entries) != EXPECTED:
        raise ValueError("Incomplete release manifest")
    for panel in PANELS:
        header = json.loads((ROOT / "evidence/weights" / (panel + ".json")).read_bytes())
        if entries[panel + "-checkpoints.zip"] != header["archive_sha256"]:
            raise ValueError("Archive differs from experiment records for " + panel)
    for folder, files in (
        ("output/pdf", ("confirmation.pdf", "confirmation-source.tar.gz")),
        ("media", ("demo.mp4", "demo.vtt")),
        ("release", ("dashboard.html", "autoresearch_x-0.1.0-py3-none-any.whl")),
    ):
        for name in files:
            if sha(ROOT / folder / name) != entries[name]:
                raise ValueError("Manifest differs from checkout for " + name)
    return entries


def verify(paths):
    index = inventory()
    index["SHA256SUMS"] = sha(MANIFEST)
    for path in paths:
        if path.name not in index:
            raise ValueError("Unknown release asset " + path.name)
        if sha(path) != index[path.name]:
            raise ValueError("SHA-256 mismatch for " + path.name)
        print("Verified", path.name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*", help="named release downloads")
    parser.add_argument(
        "--all", type=Path, metavar="DIRECTORY", help="check every asset in one directory"
    )
    args = parser.parse_args()
    if bool(args.files) == bool(args.all):
        parser.error("give one or more files, or --all DIRECTORY")
    paths = args.files or [args.all / name for name in sorted(EXPECTED | {"SHA256SUMS"})]
    try:
        verify(paths)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
