"""Wrap setuptools metadata and an explicit source inventory in a pure-Python wheel."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(out):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    name = f"autoresearch_x-{version}"
    if not out.is_dir():
        out.mkdir(parents=True)
    target = out / (name + "-py3-none-any.whl")
    if target.exists():
        raise SystemExit("choose a new output directory")
    local = ROOT / "work"
    local.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pack-", dir=local) as stage:
        _pack(Path(stage), name, target)


def _pack(stage, name, target):
    unpacked = stage / "wheel"
    info = unpacked / (name + ".dist-info")
    (info / "licenses").mkdir(parents=True)
    source_files = [p for p in (ROOT / "arx").glob("*.py")]
    source_files.extend(ROOT / "arx/site" / n for n in ("app.css", "app.js", "index.html"))
    source_files.append(ROOT / "arx/priors/fresh.json")
    inventory = (
        subprocess.check_output(["git", "ls-files", "-z", "arx"], cwd=ROOT).decode().split("\0")
    )
    # The explicit file list prevents accidental exports. A new tracked runtime
    # dependency must also be accounted for before producing a distribution.
    if {str(p.relative_to(ROOT)) for p in source_files} != set(filter(None, inventory)):
        raise ValueError("review the changed package inventory before building")
    expected = {}
    for file in source_files:
        dest = file.relative_to(ROOT)
        if file.is_symlink() or str(dest) not in inventory:
            raise ValueError("package member outside reviewed sources")
        (unpacked / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, unpacked / dest)
        expected[str(dest)] = hashlib.sha256(file.read_bytes()).digest()
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            'from setuptools import setup;import sys;setup(script_args=["egg_info","--egg-base",sys.argv[1]])',
            stage,
        ],
        cwd=ROOT,
        check=True,
    )
    metadata = stage / "autoresearch_x.egg-info"
    shutil.copyfile(metadata / "PKG-INFO", info / "METADATA")
    shutil.copyfile(metadata / "entry_points.txt", info / "entry_points.txt")
    shutil.copyfile(metadata / "top_level.txt", info / "top_level.txt")
    shutil.copyfile(ROOT / "LICENSE", info / "licenses/LICENSE")
    (info / "WHEEL").write_text(
        "Wheel-Version: 1.0\nGenerator: wheel pack\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    # ZIP's earliest representable timestamp keeps the wheel stable across tag,
    # shallow and full checkouts when only the evidence and report have changed.
    epoch = "315532800"
    subprocess.run(
        [sys.executable, "-m", "wheel", "pack", "--dest-dir", target.parent, unpacked],
        check=True,
        cwd=ROOT,
        env={**os.environ, "SOURCE_DATE_EPOCH": epoch},
    )
    with zipfile.ZipFile(target) as package:
        members = set(expected) | {
            name + ".dist-info/" + item
            for item in (
                "METADATA",
                "WHEEL",
                "RECORD",
                "entry_points.txt",
                "top_level.txt",
                "licenses/LICENSE",
            )
        }
        if set(package.namelist()) != members or package.testzip():
            raise ValueError("unexpected wheel content")
        for file, sha in expected.items():
            if hashlib.sha256(package.read(file)).digest() != sha:
                raise ValueError("wheel bytes changed")
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out.resolve())
