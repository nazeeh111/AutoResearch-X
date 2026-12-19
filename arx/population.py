"""Only the reviewed, pinned subset may be imported for population selection."""

from pathlib import Path

from .common import check, digest

PINS = {
    "config.py": "b24e959febdd6c6c081c7592e27c5a32521b0bf4cee1f922e91294981e12ffba",
    "database.py": "5389f9873586331e7eb95ad72ed80b5a3fb542ca17065898260036c270640d4a",
    "population.py": "4d24adef0d55d215cc043547c13a9723eb0fa2ca1fcd605daef0e107fec64558",
    "utils/code_utils.py": "0e3c5d0e4cf133ddeacd858c2ad69a243b98721813cc9ce404c3b10488bddf96",
    "utils/metrics_utils.py": "f5b4d9861946db4c45f62d216c2b936d9789c94ac874e486fe014e7eed884340",
    "__init__.py": digest(b""),
    "utils/__init__.py": digest(b""),
}


def verify_population(folder):
    check(folder, "prepare OpenEvolve with scripts/prepare.py archive and pass --population")
    root = Path(folder) / "openevolve"
    for name, key in PINS.items():
        check(digest((root / name).read_bytes()) == key, "population code mismatch")
    return digest(PINS)
