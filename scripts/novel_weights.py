"""Check and rescore the larger-model stress test without executable checkpoints."""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import sys
import time
import zipfile
from pathlib import Path

from checkpoints import EVIDENCE, tensors
from transfer import corpus
from transfer import run as transfer_run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, number, read, seed_of  # noqa:E402

PANEL = EVIDENCE / "novel"
TARGET = EVIDENCE / "weights/novel.json"


def unpack(raw, key, *, step=512):
    check(digest(raw) == key, "different checkpoint")
    tensors(raw, step, width=64, depth=3)


def score(raw, recipe, seed, text):
    import torch
    from safetensors.torch import load

    from arx.training import Decoder

    values = load(raw)
    check(all(bool(torch.isfinite(v).all()) for v in values.values()), "nonfinite weight")
    model = Decoder(recipe, width=64, depth=3)
    model.load_state_dict({k[2:]: v for k, v in values.items() if k.startswith("w.")})
    model.eval()
    at = 580000 + random.Random(seed_of(seed, "heldout")).randrange(110000 - 8192)
    piece = torch.tensor(list(text[at : at + 8193]), dtype=torch.long)
    with torch.inference_mode():
        prediction = model(piece[:-1].reshape(128, 64)).double()
        target = piece[1:].reshape(128, 64, 1)
        logp = prediction.log_softmax(-1).gather(2, target).flatten()
        return -math.fsum(logp.tolist()) / (len(logp) * math.log(2))


def check_index(panel, meta):
    seal, rows = read(panel / "freeze.json"), read(panel / "fits.json")
    check(
        meta["freeze"] == digest(seal)
        and meta["cohort"] == digest(rows)
        and meta["jobs"] == len(rows) == len(meta["scores"])
        and meta["weights"] == {r["job"]: r["weights"] for r in rows}
        and meta["distinct_files"] == len(set(meta["weights"].values())),
        "wrong checkpoint index",
    )
    errors = [abs(r["score"] - meta["scores"][r["job"]]) for r in rows]
    check(max(errors) == meta["max_error"] <= 1e-6 and number(meta["audit_s"], 0), "score mismatch")


def inventory(panel, source=None):
    if source:
        for artifact in ("freeze.json", "fits.json", "summary.json"):
            check(
                read(source / artifact) == read(panel / artifact), "disagreement with private study"
            )
    seal, rows = read(panel / "freeze.json"), read(panel / "fits.json")
    check((seal["steps"], seal["width"], seal["depth"]) == (512, 64, 3), "wrong model")
    keys = sorted(set(r["weights"] for r in rows))
    check(
        all(len(k) == 64 and all(x in "0123456789abcdef" for x in k) for k in keys), "invalid key"
    )
    return seal, rows, keys


def make_zip(source, archive, keys):
    check(not archive.exists(), "choose an unused path")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for key in keys:
            file = source / "private" / (key + ".safetensors")
            check(
                not file.is_symlink() and file.is_file() and file.stat().st_size < 2_000_000,
                "missing or unsafe state",
            )
            raw = file.read_bytes()
            unpack(raw, key)
            name = zipfile.ZipInfo("checkpoints/" + file.name)
            name.create_system = 3
            name.external_attr = 0o100644 << 16
            z.writestr(name, raw)


def inspect(archive, keys, recipes, rows, text):
    scores = {}
    with zipfile.ZipFile(archive) as z:
        check(
            z.namelist() == ["checkpoints/" + k + ".safetensors" for k in keys],
            "unexpected members",
        )
        for item, key in zip(z.infolist(), keys, strict=True):
            check(
                item.file_size < 2_000_000
                and item.compress_type == zipfile.ZIP_STORED
                and item.external_attr == 0o100644 << 16,
                "member metadata",
            )
            raw = z.read(item)
            unpack(raw, key)
            if text is not None:
                for r in rows:
                    if r["weights"] == key:
                        scores[r["job"]] = score(raw, recipes[r["recipe"]], r["seed"], text)
    return scores


def run(archive, source=None, *, rescore=False):
    transfer_run(EVIDENCE / "bytes", PANEL, verify=True)
    seal, rows, keys = inventory(PANEL, source)
    started = time.monotonic()
    if source:
        check(not TARGET.exists(), "prior check in place")
        make_zip(source, archive, keys)
    with archive.open("rb") as fh:
        checksum = hashlib.file_digest(fh, "sha256").hexdigest()
    if not source:
        known = read(TARGET)
        check_index(PANEL, known)
        check(
            known["archive_sha256"] == checksum and known["bytes"] == archive.stat().st_size,
            "archive changed",
        )
    text = None
    if source or rescore:
        import torch

        torch.set_num_threads(1)
        text = corpus()
    recipes = {digest(r): r for r in seal["candidates"].values()}
    scores = inspect(archive, keys, recipes, rows, text)
    if scores:
        record = {
            "archive_sha256": checksum,
            "bytes": archive.stat().st_size,
            "freeze": digest(seal),
            "cohort": digest(rows),
            "jobs": len(rows),
            "distinct_files": len(keys),
            "max_error": max(abs(r["score"] - scores[r["job"]]) for r in rows),
            "weights": {r["job"]: r["weights"] for r in rows},
            "scores": scores,
            "audit_s": time.monotonic() - started,
        }
        check_index(PANEL, record)
        if source:
            atomic(TARGET, record)
        print(
            "Recomputed", len(scores), "fit scores with maximum absolute error", record["max_error"]
        )
    print("Verified", len(keys), "checkpoint files", checksum)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("--build-from", type=Path)
    p.add_argument("--rescore", action="store_true")
    a = p.parse_args()
    run(a.archive, a.build_from, rescore=a.rescore)
