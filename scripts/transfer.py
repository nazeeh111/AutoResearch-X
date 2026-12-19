"""Hold the nomination fixed while changing the model, book and training horizon."""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prepare import blob, fetch  # noqa: E402

from arx.audit import verify_freeze  # noqa: E402
from arx.common import atomic, check, digest, read, seed_of  # noqa: E402
from arx.contract import POLICIES  # noqa: E402
from arx.provenance import engine  # noqa: E402
from arx.study import exclusive  # noqa: E402
from arx.worker import deadline  # noqa: E402

BOOK = "81db45c9c48c592f0b77f01fc59e677ad0a5634e"
FILE = "20c3737a33af2501e4c0597285ad630ef42e8e46"
STEPS = 512
CAP = 4 * 3600
STARTS = 5


def inputs(root):
    header = read(root / "study.json")
    freeze = read(root / "freeze.json")
    engine(header, cold=True)
    verify_freeze(root, header, freeze)
    check(
        header["plan"]["evaluator"] == "nanochat" and header["seed"] == 41321,
        "expected primary study",
    )
    candidates = {"baseline": header["base"]["recipe"]}
    failed = []
    for arm in POLICIES:
        row = freeze["campaigns"]["r000-" + arm]
        if row["candidate"] is None:
            failed.append(arm)
        else:
            candidates[arm] = row["recipe"]
    seeds = [seed_of("Austen-stress", n) for n in range(STARTS)]
    return {
        "candidates": candidates,
        "failed_search": failed,
        "seeds": seeds,
        "study": digest(header),
        "freeze": digest(freeze),
        "corpus": BOOK,
        "blob": FILE,
        "script": digest(Path(__file__).read_bytes()),
        "steps": STEPS,
        "seconds": CAP,
        "width": 64,
        "depth": 3,
        "context": 64,
        "training": [12000, 512000],
        "development": [512000, 580000],
        "final": [580000, 690000],
    }


def jobs(seal):
    recipes = {digest(recipe): recipe for recipe in seal["candidates"].values()}
    for seed in seal["seeds"]:
        queue = sorted(recipes)
        random.Random(seed).shuffle(queue)
        for key in queue:
            yield seed, key, recipes[key]


def corpus():
    repo = fetch("GITenberg/Pride-and-Prejudice_1342", BOOK)
    content = blob(repo, BOOK, "1342-0.txt")
    check(
        len(content) == 724725
        and hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        == FILE,
        "unexpected book",
    )
    return content


def final_data(raw, seed):
    import torch

    offset = random.Random(seed_of(seed, "heldout")).randrange(110000 - 8192)
    block = torch.frombuffer(
        bytearray(raw[580000 + offset : 580000 + offset + 8193]), dtype=torch.uint8
    ).long()
    return block[:-1].view(128, 64), block[1:].view(128, 64)


def fit(folder, bind, seed, key, recipe, text, cap):
    import torch
    from torch.nn import functional as F

    from arx.training import Decoder, restore, score, snapshot, text_batch

    job = digest([bind, seed, key])
    state = folder / "private" / f"{job}.json"
    checkpoint = read(state) if state.exists() else None
    if checkpoint:
        check(checkpoint["job"] == job, "unexpected training receipt")
        check(digest(checkpoint["state"]) == checkpoint["sha256"], "state changed")
        info = checkpoint["state"]
    else:
        info = {"step": 0, "curve": [], "train_s": 0.0, "evaluation_s": 0.0, "active_s": 0.0}
    started = time.monotonic()
    previous_time = info["active_s"]
    torch.manual_seed(seed)
    model = Decoder(recipe, width=64, depth=3)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=recipe["lr"],
        weight_decay=recipe["decay"],
        betas=(0.9, recipe["beta2"]),
        foreach=False,
    )
    if info["step"]:
        raw = (state.parent / (info["weights"] + ".safetensors")).read_bytes()
        check(
            digest(raw) == info["weights"] and restore(model, optimizer, raw) == info["step"],
            "bad weights",
        )
    train = torch.frombuffer(bytearray(text[12000:512000]), dtype=torch.uint8)
    dev = torch.frombuffer(bytearray(text[512000:580000]), dtype=torch.uint8)
    started_train = time.monotonic()
    for step in range(info["step"] + 1, STEPS + 1):
        x, y = text_batch(train, seed_of(seed, step), 4, 64, "cpu")
        lr = (
            recipe["lr"]
            * min(1, step / max(1, recipe["warmup"]))
            * max(0.15, 1 - recipe["anneal"] * step / STEPS)
        )
        optimizer.param_groups[0]["lr"] = lr
        optimizer.zero_grad(set_to_none=True)
        logits = model(x)
        F.cross_entropy(logits.flatten(0, 1), y.flatten()).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        if step % 32 == 0:
            info["train_s"] += time.monotonic() - started_train
            before = time.monotonic()
            model.eval()
            metric, _ = score(model, *text_batch(dev, seed_of(seed, "dev"), 32, 64, "cpu"))
            info["curve"].append([step, metric])
            info["evaluation_s"] += time.monotonic() - before
            weights = snapshot(model, optimizer, step)
            name = digest(weights)
            atomic(state.parent / (name + ".safetensors"), weights)
            info.update(
                step=step, weights=name, active_s=previous_time + time.monotonic() - started
            )
            atomic(state, {"job": job, "state": info, "sha256": digest(info)})
            model.train()
            started_train = time.monotonic()
    model.eval()
    before = time.monotonic()
    result, details = score(model, *final_data(text, seed))
    info["evaluation_s"] += time.monotonic() - before
    info["active_s"] = previous_time + time.monotonic() - started
    check(info["active_s"] <= cap, "transfer allocation exceeded")
    return {
        **info,
        "job": job,
        "seed": seed,
        "recipe": key,
        "parameters": sum(p.numel() for p in model.parameters()),
        "score": result,
        "cross_check": details["trainer_bpb"],
        "targets": details["targets"],
    }


def summarize(seal, rows):
    expected = list(jobs(seal))
    check(len(rows) == len(expected), "incomplete stress cohort")
    readings = {}
    for row, (seed, key, _) in zip(rows, expected):
        check(
            row["job"] == digest([digest(seal), seed, key])
            and row["seed"] == seed
            and row["recipe"] == key
            and row["step"] == STEPS,
            "wrong stress job",
        )
        check(
            [x for x, _ in row["curve"]] == list(range(32, STEPS + 1, 32))
            and abs(row["score"] - row["cross_check"]) < 2e-5
            and row["targets"] == 8192,
            "stress metrics",
        )
        readings[seed, key] = row["score"]
    result = {}
    base = digest(seal["candidates"]["baseline"])
    for method, recipe in seal["candidates"].items():
        vals = [readings[seed, digest(recipe)] for seed in seal["seeds"]]
        gains = [readings[seed, base] - val for seed, val in zip(seal["seeds"], vals)]
        result[method] = {
            "mean": math.fsum(vals) / len(vals),
            "gains": gains,
            "mean_gain": math.fsum(gains) / len(gains),
            "pass": min(gains) > 0.003,
        }
    return {
        "settings": result,
        "cohort": digest(rows),
        "fits": len(rows),
        "seconds": math.fsum(r["active_s"] for r in rows),
    }


def run(source, folder, verify=False):
    seal = inputs(source)
    target = folder / "freeze.json"
    if target.exists() or verify:
        check(read(target) == seal, "new stress inputs")
    else:
        atomic(target, seal)
    results = folder / "fits.json"
    rows = read(results) if results.exists() or verify else []
    report = folder / "summary.json"
    if verify or report.exists():
        expected = summarize(seal, rows)
        check(expected == read(report), "changed stress verdict")
        return expected
    # The full nomination cohort is now committed. The first byte access is below.
    text = corpus()
    import torch

    torch.set_num_threads(1)
    for index, (seed, key, recipe) in enumerate(jobs(seal)):
        if index < len(rows):
            check(rows[index]["job"] == digest([digest(seal), seed, key]), "unexpected prior job")
            continue
        remaining = CAP - sum(r["active_s"] for r in rows)
        with deadline(remaining):
            row = fit(folder, digest(seal), seed, key, recipe, text, remaining)
        rows.append(row)
        atomic(results, rows)
        print(f"Committed fit {index + 1}, {row['active_s']:.1f}s", flush=True)
    summary = summarize(seal, rows)
    atomic(report, summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(run(args.study, args.output, verify=True))
    else:
        with exclusive(args.output):
            print(run(args.study, args.output))
