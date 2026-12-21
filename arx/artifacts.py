"""Reduce a completed study to an explicit allowlist. Never traverse private output trees."""

from __future__ import annotations

import math
from pathlib import Path

from .audit import replay
from .common import atomic, check, digest, read
from .contract import NEURAL, patch, snapshot
from .ledger import Ledger
from .provenance import engine
from .study import campaign_names


def promotion(root, campaign, out, repo=None):
    root, out = Path(root), Path(out)
    if (root / "exchange.json").is_file():
        from .campaign import replay_exchange

        result = replay_exchange(root)
        check(str(campaign) in result.get("outcomes", {}), "no such confirmed trial")
        verdict = result["outcomes"][str(campaign)]
        header = read(root / "exchange.json")
        candidate = header["proposals"][int(campaign)]["recipe"]
    else:
        verdict = replay(root, campaign)[campaign]
        header = read(root / "study.json")
        candidate = read(root / "freeze.json")["campaigns"][campaign]["recipe"]
    check(verdict["verdict"] == "promote", "candidate did not pass paired confirmation")
    if repo is not None:
        current = snapshot(header["plan"], repo)
        check(
            current["blob"] == header["base"]["blob"],
            "the target file has changed since confirmation",
        )
    raw = patch(header["plan"], header["base"], candidate).encode()
    check(raw and out.suffix == ".patch" and not out.exists(), "choose an unused .patch file")
    atomic(out, raw)
    return {"campaign": campaign, "sha256": digest(raw), "path": str(out)}


def bundle(root, out, weights=()):
    """Create a new local export. Requires deliberate selection of any weight files."""
    root, out = Path(root), Path(out)
    check(not out.exists(), "choose a new evidence directory")
    decisions = replay(root)
    header = read(root / "study.json")
    freeze = read(root / "freeze.json")
    plan = header["plan"]
    check(set(weights) <= set(decisions), "unknown checkpoint campaign")
    check(not weights or plan["evaluator"] in NEURAL, "no model weights in this task")
    out.mkdir(parents=True)
    items = {}
    for name in (
        "study.json",
        "freeze.json",
        "calibration.json",
        "decisions.json",
        "traces/history.json",
    ):
        file = root / name
        if file.is_file():
            atomic(out / name, file.read_bytes())
    for name, _, _ in campaign_names(header):
        target = "traces/" + name + ".json"
        log = Ledger(root, name, digest(header))
        check(log.head == decisions[name]["head"], "run changed during export")
        atomic(out / target, (root / target).read_bytes())
        entry = {}
        if decisions[name]["verdict"] == "promote":
            raw = patch(plan, header["base"], freeze["campaigns"][name]["recipe"]).encode()
            check(raw, "promotion without a change")
            atomic(out / "patches" / (name + ".patch"), raw)
            entry["patch"] = digest(raw)
        if name in weights:
            # Preserve both arms of the first matched pair, in each setting.
            check("settings" in decisions[name], "incomplete run")
            selected = {}
            for row in log.rows:
                if row["phase"] != "confirm" or "-00-" not in row["id"]:
                    continue
                key = row["checkpoint"]
                blob = log.blob(key)
                check(blob is not None, "checkpoint unavailable")
                atomic(out / "checkpoints" / (key + ".safetensors"), blob)
                selected[row["id"]] = key
            check(len(selected) == 4, "incomplete reference pairs")
            entry["weights"] = selected
        if entry:
            items[name] = entry
    atomic(out / "artifacts.json", items)
    check(replay(out) == decisions, "export did not replay")
    return {
        "directory": str(out),
        "campaigns": len(decisions),
        "patches": sum("patch" in i for i in items.values()),
        "model_receipts": sum(len(i.get("weights", {})) for i in items.values()),
    }


def rescore(root, campaign, data):
    """Recompute the held-out metric directly from retained tensors on CPU."""
    import torch
    from safetensors.torch import load

    from .training import Decoder, batches, score, synthesize

    root = Path(root)
    replay(root, campaign)
    header = read(root / "study.json")
    engine(header, cold=True)
    check(header["plan"]["evaluator"] in NEURAL, "not a neural campaign")
    manifest = read(root / "artifacts.json")
    keys = manifest.get(campaign, {}).get("weights", {})
    check(bool(keys), "no retained weight files for that campaign")
    log = Ledger(root, campaign, digest(header))
    torch.set_num_threads(1)
    readings = {}
    for row in log.rows:
        if row["id"] not in keys:
            continue
        raw = (root / "checkpoints" / (keys[row["id"]] + ".safetensors")).read_bytes()
        check(digest(raw) == row["checkpoint"], "checkpoint mismatch")
        state = load(raw)
        check(int(state["at"]) == row["end"], "wrong checkpoint step")
        model = Decoder(row["recipe"])
        model.load_state_dict({k[2:]: v for k, v in state.items() if k.startswith("w.")})
        model.eval()
        batches_for, _, test = batches({**row, "device": "cpu"}, data)
        x, y = batches_for(test, 0)
        value, details = score(model, x, y)
        check(
            math.isclose(value, row["score"], abs_tol=2e-5, rel_tol=1e-5),
            "weight did not reproduce metric",
        )
        if row["task"] == "trace-rtl":
            actual = synthesize(model, x, y)
            check(
                all(row["details"][k] == v for k, v in actual.items()), "RTL truth checks changed"
            )
            details.update(actual)
        readings[row["id"]] = {
            "score": value,
            "error": abs(value - row["score"]),
            "details": details,
        }
    check(len(readings) == len(keys), "missing score receipt")
    return readings
