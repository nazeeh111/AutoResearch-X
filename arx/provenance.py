"""Bind a ledger to a supported engine, then independently check retained artifacts."""

from __future__ import annotations

import re
from pathlib import Path

from .common import check, digest, read, source_id
from .contract import NEURAL, POLICIES
from .ledger import Ledger

# Exact public measurement implementation from the first release commit.
V1_COMMIT = "767fe60d1e0c8d61f4ae3dd8ea2000b0b8d1750c"
V1 = "d83ae2a55d5f2fb44f54960f3fba75977b01da8341b356ffeda0cd3ae1cf31e8"
V2 = "8b2fd44d91a1821d5048ee981154967b2392ad12e9c912ef530a6d8601963e73"
V2_COMMIT = "c631955a85c5a366529c1d77f744c8074bf94fd4"
LEGACY_TASKS = {
    "training.py": "8f5bcd5623b775d381c89baaec25dc789281a5c7fd467698c0d5cd19d53d9b49",
    "tasks.py": "6642dc7b892c6b380b5fe74d890436b182ed39d8cb26007f967c783f4d0fe730",
}


def engine(header, *, cold=False):
    check(
        header["policies"]
        and set(header["policies"]) <= set(POLICIES)
        and len(set(header["policies"])) == len(header["policies"]),
        "unknown or duplicate method",
    )
    check(type(header["repeats"]) is int and 1 <= header["repeats"] <= 1000, "incorrect repeats")
    check(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", header["base"]["commit"]), "input revision")
    version = header["schema"]
    check(type(version) is int, "invalid protocol version")
    if version in (1, 2):
        source, commit = (V1, V1_COMMIT) if version == 1 else (V2, V2_COMMIT)
        check(header["source"] == source, "unrecognized legacy source")
        if cold:
            for name, key in LEGACY_TASKS.items():
                check(
                    digest(Path(__file__).with_name(name).read_bytes()) == key,
                    "use the original training and task implementation",
                )
        return {
            "version": version,
            "source": source,
            "measurement_commit": commit,
            "reader": "compatible",
        }
    check(version == 3 and header["source"] == source_id(), "wrong controller source")
    if "openevolve" in header["policies"]:
        check(
            header["versions"].get("population_order") == "insertion-migration-1",
            "population order mismatch",
        )
    return {"version": version, "source": header["source"], "reader": "identical"}


def checkpoint_check(root, header, campaign, *, require_all=False):
    """Check every available weight file, distinguish portable records from missing state."""
    root = Path(root)
    neural = header["plan"]["evaluator"] in NEURAL
    ledger = Ledger(root, campaign, digest(header))
    hashes = {r["checkpoint"] for r in ledger.rows if "error" not in r} if neural else set()
    check(
        None not in hashes and all(re.fullmatch("[a-f0-9]{64}", s) for s in hashes),
        "invalid checkpoint fingerprint",
    )
    checked = set()
    if ledger.folder.is_dir():
        for key in hashes:
            ledger.blob(key)
            checked.add(key)
    published = root / "artifacts.json"
    if published.exists():
        entries = read(published).get(campaign, {})
        by_id = {r["id"]: r for r in ledger.rows}
        for label, key in entries.get("weights", {}).items():
            check(key in hashes and by_id[label]["checkpoint"] == key, "unbound saved weight")
            path = root / "checkpoints" / (key + ".safetensors")
            check(
                path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == key,
                "missing or changed public checkpoint",
            )
            checked.add(key)
        verdict = read(root / "decisions.json")[campaign]
        check(
            ("patch" in entries) == (verdict["verdict"] == "promote"),
            "patch set does not match decisions",
        )
        if "patch" in entries:
            check(verdict["verdict"] == "promote", "published patch failed confirmation")
            path = root / "patches" / (campaign + ".patch")
            nominee = read(root / "freeze.json")["campaigns"][campaign]["candidate"]
            expected = by_id[nominee]["patch"].encode()
            check(
                bool(expected)
                and digest(expected) == entries["patch"]
                and path.is_file()
                and not path.is_symlink()
                and path.read_bytes() == expected,
                "mismatched promotion patch",
            )
    if require_all:
        check(hashes == checked, "checkpoint set incomplete")
    return {"expected": len(hashes), "verified": len(checked)}
