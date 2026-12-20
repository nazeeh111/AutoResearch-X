"""Fetch only the requested data directories and reconstruct the original verified ZIPs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

if __package__:
    from .verify_assets import PANELS, ROOT, inventory, sha
else:
    from verify_assets import PANELS, ROOT, inventory, sha

REPOSITORY = "https://github.com/nazeeh111/AutoResearch-X.git"
TAG = "checkpoints-v0.1.0"
REVISION = "6c35ac1306d1e4dc0629d04bf818afeb0e9ac438"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def files(panel):
    require(panel in PANELS, "unknown study")
    meta = json.loads((ROOT / "evidence/weights" / (panel + ".json")).read_bytes())
    values = meta.get("roles", meta.get("weights"))
    keys = sorted(set(values.values()))
    require(
        len(values) == meta["jobs"]
        and len(keys) == meta["distinct_files"]
        and all(re.fullmatch(r"[a-f0-9]{64}", k) for k in keys),
        "invalid checkpoint inventory",
    )
    return [k + ".safetensors" for k in keys]


def make_archive(directory, output, names):
    """The fixed ZIP metadata is identical to the original archive builder."""
    require(directory.is_dir() and not directory.is_symlink(), "missing or unsafe data directory")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as z:
        for name in names:
            src = directory / name
            require(
                re.fullmatch(r"[a-f0-9]{64}\.safetensors", name)
                and not src.is_symlink()
                and src.is_file()
                and 0 < src.stat().st_size < 2_000_000,
                "missing or unsafe state " + name,
            )
            data = src.read_bytes()
            require(hashlib.sha256(data).hexdigest() == src.stem, "corrupt state " + name)
            info = zipfile.ZipInfo("checkpoints/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)


def write(out, name, expected, writer):
    path = out / name
    if path.exists() or path.is_symlink():
        require(sha(path) == expected, "existing file differs, choose a new directory for " + name)
    else:
        with tempfile.NamedTemporaryFile(dir=out, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            writer(temp)
            require(sha(temp) == expected, "unexpected digest for " + name)
            # An atomic link never replaces an existing user file.
            os.link(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    print("Verified", path, flush=True)


def download(location, panels):
    command = ["git", "--no-replace-objects", "-c", "core.hooksPath=/dev/null"]
    subprocess.run(
        command
        + [
            "clone",
            "--no-checkout",
            "--filter=blob:none",
            "--depth=1",
            "--single-branch",
            "--branch",
            TAG,
            REPOSITORY,
            str(location),
        ],
        check=True,
    )
    command += ["-C", str(location)]
    rev = subprocess.check_output(command + ["rev-parse", "HEAD"], text=True).strip()
    require(rev == REVISION, "different checkpoint snapshot")
    subprocess.run(command + ["checkout", REVISION, "--", *panels], check=True)


def assemble(out, panels, local=None, *, extras=False):
    index = inventory()
    require(panels and set(panels) <= set(PANELS), "unknown study")
    out.mkdir(parents=True, exist_ok=True)
    pending = []
    for panel in panels:
        name = panel + "-checkpoints.zip"
        dest = out / name
        if dest.exists() or dest.is_symlink():
            require(
                sha(dest) == index[name], "existing archive differs, choose a new output directory"
            )
            print("Verified", dest, flush=True)
        else:
            pending.append(panel)
    if pending:
        work = ROOT / "work"
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir=work, prefix="models-", ignore_cleanup_errors=True
        ) as tmp:
            source = local or Path(tmp) / "snapshot"
            if local is None:
                download(source, pending)
            for panel in pending:
                name = panel + "-checkpoints.zip"
                write(
                    out,
                    name,
                    index[name],
                    lambda tmp, key=panel: make_archive(source / key, tmp, files(key)),
                )
    if extras:
        for name, expected in index.items():
            if name.endswith(".zip"):
                continue
            folder = (
                "media"
                if name.startswith("demo.")
                else "output/pdf"
                if name.startswith("confirmation")
                else "release"
            )
            src = ROOT / folder / name
            write(out, name, expected, lambda tmp, src=src: shutil.copyfile(src, tmp))
        src = ROOT / "release/SHA256SUMS"
        write(out, src.name, sha(src), lambda tmp: shutil.copyfile(src, tmp))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panels", nargs="*", metavar="STUDY", help=", ".join(PANELS))
    parser.add_argument(
        "--all",
        action="store_true",
        help="collect the entire release including docs, wheel and dashboard",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "runs/assets")
    parser.add_argument(
        "--from", dest="folder", type=Path, help="existing checkpoint snapshot for offline use"
    )
    args = parser.parse_args()
    if bool(args.panels) == bool(args.all):
        parser.error("specify study names or --all")
    try:
        assemble(
            args.out,
            PANELS if args.all else list(dict.fromkeys(args.panels)),
            args.folder,
            extras=args.all,
        )
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
