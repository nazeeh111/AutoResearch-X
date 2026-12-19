"""Reuse only an earlier development bank. Never open another campaign's test records."""

from pathlib import Path

from .common import atomic, check, digest, encode, read
from .ledger import Ledger, chain
from .policy import diverse
from .provenance import engine


def import_bank(source, target):
    root = Path(source)
    old = read(root / "study.json")
    engine(old)
    plan = old["plan"]
    check(not old.get("reuse"), "cite the original bank, not a derived copy")
    check(plan["protocol"]["history"] > 0, "empty calibration bank")
    for key in ("objective", "hardware", "evaluator", "scope", "protocol"):
        check(encode(plan[key]) == encode(target["plan"][key]), "incompatible prior " + key)
    check(
        old["runtime"].get("evaluator") == target["runtime"].get("evaluator")
        and old["runtime"].get("ssh") == target["runtime"].get("ssh"),
        "different evaluator",
    )
    check(old["base"]["sha256"] == target["base"]["sha256"], "baseline differs")
    check(
        plan["budget"]["hourly_usd"] == target["plan"]["budget"]["hourly_usd"], "incompatible rates"
    )
    for key in ("source", "machine", "system"):
        check(old[key] == target[key], "incompatible prior " + key)
    for key in ("python", "torch", "safetensors", "numpy", "zlib"):
        check(old["versions"].get(key) == target["versions"].get(key), "incompatible runtime")
    log = Ledger(root, "history", digest(old))
    meta = {"origin": digest(old), "head": log.head, "seed": old["seed"]}
    verify_bank(target, meta, log.rows)
    return meta, log.rows


def verify_bank(target, meta, rows):
    plan = target["plan"]
    check(len(rows) == plan["protocol"]["history"] * 2, "partial bank")
    check(chain(digest(["history", meta["origin"]]), rows) == meta["head"], "prior provenance")
    base = target["base"]["recipe"]
    for j, r in enumerate(rows):
        check(
            r.get("phase") == "calibration"
            and r.get("split") == "dev"
            and "error" not in r
            and r["id"] == f"h{j // 2:03d}-{j % 2 + 1}",
            "non-development evidence",
        )
        expected = base if j < 2 else diverse(plan, base, j // 2 - 1, meta["seed"])
        check(encode(r["recipe"]) == encode(expected), "prior recipe mismatch")


def bind(root, header, folder=None):
    path = root / "study.json"
    bound = read(path).get("reuse") if path.is_file() else None
    imported = None
    if folder:
        meta, imported = import_bank(folder, header)
        check(bound is None or bound == meta, "prior bank changed")
        header["reuse"] = meta
    elif bound:
        header["reuse"] = bound
    if path.is_file():
        check(encode(header) == encode(read(path)), "plan, environment or pinned source changed")
    else:
        check(set(f.name for f in root.iterdir()) == {".lock"}, "choose an empty run directory")
        atomic(path, header)
    if "reuse" in header:
        log = Ledger(root, "history", digest(header))
        if not log.path.exists():
            check(imported is not None, "supply --prior again to restore the original bank")
            atomic(log.path, {"head": chain(log.origin, imported), "rows": imported})
        verify_bank(header, header["reuse"], Ledger(root, "history", digest(header)).rows)
