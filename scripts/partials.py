"""Preserve partial byte training separately from complete endpoints and deployable patches."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, number, read  # noqa: E402
from arx.ledger import Ledger  # noqa: E402
from scripts.checkpoints import tensors  # noqa: E402

E = ROOT / "evidence"
PANELS = ("bytes", "followup", "readout")


def item(name, folder, campaign):
    key = "freeze" if name == "readout" else "study"
    header = read(folder / "study.json")
    check(header["plan"]["evaluator"] == "nanochat", "expected byte experiment")
    origin = digest(read(folder / (key + ".json")))
    log = Ledger(folder, campaign, origin)
    check(log.failed and log.rows[-1]["phase"] == "confirm", "not an incomplete confirmation")
    row = log.rows[-1]
    check(row["error_type"] and "score" not in row and row["start"] == 0, "unexpected failed role")
    return log, row


def bind(name, folder, campaign, partial, raw):
    log, row = item(name, folder, campaign)
    k = partial["step"]
    check(type(k) is int and k % 32 == 0 and 0 < k <= row["end"] == 192, "invalid saved step")
    check(digest(raw) == partial["checkpoint"], "partial tensor mismatch")
    tensors(raw, k)
    check(
        all(number(score) for i, score in partial["curve"])
        and [i for i, score in partial["curve"]] == list(range(32, k + 1, 32)),
        "development curve",
    )
    for clock in ("training_s", "evaluation_s"):
        check(
            number(partial[clock], 0) and row["cost"][clock] == partial[clock],
            "partial cost differs",
        )
    check(
        set(partial) == {"step", "checkpoint", "curve", "training_s", "evaluation_s"},
        "extra private fields",
    )
    return {
        "panel": name,
        "campaign": campaign,
        "trial": row["id"],
        "receipt": digest(row),
        "head": log.head,
        "partial": partial,
        "completed_training_tokens": 256 * k,
        "development_targets": 2048 * (k // 32),
        "scope": "Incomplete job. No held-out score, patch or promotion. Time already charged.",
    }


def save(name, source, campaign):
    log, row = item(name, source, campaign)
    check(log.recover("check") is None, "unresolved job")
    s = read(log.pending)["state"]
    check(
        s["id"] == row["id"] and s["stage"] == "done" and s["result"] == row,
        "different last effect",
    )
    partial = s["partial"]
    raw = log.blob(partial["checkpoint"])
    result = bind(name, source, campaign, partial, raw)
    out = E / "partial-work" / name / campaign
    check(not out.exists(), "existing public receipt")
    atomic(out / "partial.safetensors", raw)
    atomic(out / "progress.json", result)
    print(
        campaign, row["id"], partial["step"], "steps", result["completed_training_tokens"], "tokens"
    )


def rescore_dev(name, panel, arm, raw, data, partial):
    import torch
    from safetensors.torch import load

    from arx.training import Decoder, batches, score

    torch.set_num_threads(1)
    _, row = item(name, panel, arm)
    model = Decoder(row["recipe"])
    arrays = load(raw)
    check(all(bool(torch.isfinite(v).all()) for v in arrays.values()), "invalid tensor value")
    model.load_state_dict({k[2:]: v for k, v in arrays.items() if k.startswith("w.")})
    model.eval()
    batch, _, _ = batches({**row, "device": "cpu"}, data)
    value, _ = score(model, *batch("dev", 0))
    check(abs(value - partial["curve"][-1][1]) <= 1e-6, "development reading differs")
    print("Verified development reading", name, arm, partial["step"], value)


def verify(name, panel, *, data=None):
    root = E / "partial-work" / name
    amounts = {}
    for arm in sorted(root.glob("*")):
        check(
            arm.is_dir()
            and {p.name for p in arm.iterdir()} == {"partial.safetensors", "progress.json"},
            "unexpected partial state files",
        )
        receipt = read(arm / "progress.json")
        expected = bind(
            name, panel, arm.name, receipt["partial"], (arm / "partial.safetensors").read_bytes()
        )
        check(receipt == expected, "changed unfinished job")
        if data is not None:
            rescore_dev(
                name,
                panel,
                arm.name,
                (arm / "partial.safetensors").read_bytes(),
                data,
                receipt["partial"],
            )
        amounts[arm.name] = receipt["completed_training_tokens"]
    for f in (panel / "traces").glob("r*.json"):
        rows = read(f)["rows"]
        if not rows:
            continue
        row = rows[-1]
        if (
            row["phase"] == "confirm"
            and "error" in row
            and "score" not in row
            and row["cost"]["training_s"]
        ):
            check(f.stem in amounts, "unreported training time on incomplete work")
    print(
        name,
        "unfinished jobs with recoverable steps",
        len(amounts),
        "tokens",
        sum(amounts.values()),
        flush=True,
    )
    return amounts


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=PANELS)
    p.add_argument("--source", type=Path)
    p.add_argument("--rescore-dev", type=Path, help="verify only the saved development reading")
    p.add_argument("--save", metavar="CAMPAIGN")
    args = p.parse_args()
    if args.save:
        check(args.source is not None, "specify the original source")
        save(args.name, args.source, args.save)
    verify(args.name, args.source or E / args.name, data=args.rescore_dev)
