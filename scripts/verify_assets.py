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
CURRENT = ROOT / "release/v0.2.0/SHA256SUMS"
RESCUE = ROOT / "release/v0.3.0/SHA256SUMS"
AUDIT_FILES = (
    "release/v0.3.0/autoresearch_x-0.3.0-py3-none-any.whl",
    "output/pdf/rescue.pdf",
    "output/pdf/rescue-source.tar.gz",
    "demo/rescue.html",
    "media/rescue.mp4",
    "media/rescue.vtt",
)
DOWNLOADS = (
    "release/v0.2.0/autoresearch_x-0.2.0-py3-none-any.whl",
    "output/pdf/exchange.pdf",
    "output/pdf/exchange-source.tar.gz",
    "media/decision.mp4",
    "media/decision.vtt",
    "demo/index.html",
    "demo/campaign.html",
)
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


def edition(exchange, rescue):
    if exchange and rescue:
        raise ValueError("choose one release")
    if rescue:
        return RESCUE, AUDIT_FILES
    if exchange:
        return CURRENT, DOWNLOADS
    return MANIFEST, ()


def inventory(*, exchange=False, rescue=False):
    manifest, files = edition(exchange, rescue)
    expected = {Path(path).name for path in files} if files else EXPECTED
    entries = {}
    for line in manifest.read_text("ascii").splitlines():
        key, sep, name = line.partition("  ")
        if (
            not sep
            or not re.fullmatch("[0-9a-f]{64}", key)
            or name not in expected
            or name in entries
        ):
            raise ValueError("Unexpected release manifest entry")
        entries[name] = key
    if set(entries) != expected:
        raise ValueError("Incomplete release manifest")
    if files:
        for path in files:
            if sha(ROOT / path) != entries[Path(path).name]:
                raise ValueError("Manifest differs from checkout for " + path)
        return entries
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


def verify(paths, *, exchange=False, rescue=False):
    index = inventory(exchange=exchange, rescue=rescue)
    index["SHA256SUMS"] = sha(edition(exchange, rescue)[0])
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
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--exchange", action="store_true", help="check the 0.2.0 release")
    group.add_argument("--rescue", action="store_true", help="check the 0.3.0 release")
    args = parser.parse_args()
    _, files = edition(args.exchange, args.rescue)
    if (args.files and args.all) or not (args.files or args.all or files):
        parser.error("give one or more files, or --all DIRECTORY")
    paths = args.files
    if args.all:
        expected = {Path(p).name for p in files} if files else EXPECTED
        paths = [args.all / name for name in sorted(expected | {"SHA256SUMS"})]
    try:
        verify(paths, exchange=args.exchange, rescue=args.rescue)
        if not paths:
            print("Verified", len(files), "release files in this checkout")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
