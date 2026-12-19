"""Decode an RTL checkpoint and independently execute every resulting circuit in Icarus."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, read  # noqa: E402


def command(name):
    if shutil.which(name):
        return [name]
    if shutil.which("stack+"):
        return ["stack+", "native", name]
    raise RuntimeError("put iverilog and vvp on PATH")


def expected(trace):
    # Derive the reference solely from the input trace, accepting either order.
    check(re.fullmatch("[0-7][01]" * 8, trace), "invalid address/value trace")
    values = dict(zip(trace[::2], trace[1::2]))
    check(len(values) == 8, "ambiguous address")
    return "".join(values[str(i)] for i in reversed(range(8)))


def program(words):
    lines = [
        "// Model outputs are constrained to eight binary digits.",
        "// The leftmost bit is the output at address seven.",
    ]
    for k, bits in enumerate(words):
        check(re.fullmatch("[01]{8}", bits), "not a truth word")
        lines.extend(
            [
                f"module lut_{k}(input [2:0] i, output y);",
                f"  localparam [7:0] T = 8'b{bits};",
                "  assign y = T[i];",
                "endmodule",
            ]
        )
    lines += ["module bench;", "  reg [2:0] i;", f"  wire [{len(words) - 1}:0] y;"]
    lines += [f"  lut_{k} uut_{k}(i,y[{k}]);" for k in range(len(words))]
    lines += ["  initial begin"] + [f'    i = 3\'d{a}; #1; $display("%b",y);' for a in range(8)]
    return ("\n".join(lines + ["  end", "endmodule"]) + "\n").encode()


def simulate(raw, truth):
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="hdl-", dir=work)
    Path(tmp, "lut.v").write_bytes(raw)
    subprocess.run(
        command("iverilog") + ["-g2012", "-s", "bench", "-o", "check.vvp", "lut.v"],
        cwd=tmp,
        timeout=90,
        check=True,
    )
    records = subprocess.check_output(
        command("vvp") + ["check.vvp"], cwd=tmp, timeout=60, text=True
    ).splitlines()
    check(
        len(records) == 8 and all(re.fullmatch("[01]" + f"{{{len(truth)}}}", r) for r in records),
        "invalid simulation output",
    )
    predicted = ["".join(records[i][-1 - k] for i in reversed(range(8))) for k in range(len(truth))]
    exact = sum(x == y for x, y in zip(predicted, truth))
    hits = sum(u == v for x, y in zip(predicted, truth) for u, v in zip(x, y))
    return {
        "circuits": len(truth),
        "exact": exact,
        "input_checks": len(truth) * 8,
        "correct_bits": hits,
        "outputs": predicted,
    }


def decode(root, row):
    import torch
    from safetensors.torch import load

    from arx.training import Decoder, batches

    raw = (root / "checkpoints" / (row["checkpoint"] + ".safetensors")).read_bytes()
    check(digest(raw) == row["checkpoint"], "weight hash")
    model = Decoder(row["recipe"])
    model.load_state_dict({k[2:]: v for k, v in load(raw).items() if k.startswith("w.")})
    model.eval()
    batch, _, split = batches({**row, "device": "cpu"}, None)
    x, _ = batch(split, 0)
    inputs = x[:, :-7]
    traces = [bytes(t).decode("ascii")[3:19] for t in inputs.tolist()]
    with torch.no_grad():
        for _ in range(8):
            logits = model(inputs)[:, -1, :]
            digits = torch.where(logits[:, 49] > logits[:, 48], 49, 48)
            inputs = torch.cat((inputs, digits[:, None]), 1)
    return traces, [bytes(t[-8:]).decode("ascii") for t in inputs.tolist()]


def performance(root):
    """Count exact circuits apart from token-level loss and deduplicate reference jobs."""
    grouped = {}
    totals = {}
    for path in sorted((root / "traces").glob("r*.json")):
        block, method = path.stem.split("-", 1)
        for row in read(path)["rows"]:
            if row["phase"] != "confirm" or "error" in row:
                continue
            details = row["details"]
            n = details["circuits"]
            correct_bits = round(details["truth_table_accuracy"] * 8 * n)
            check(
                0 <= details["exact"] <= n and 8 * details["exact"] <= correct_bits <= 8 * n,
                "invalid circuit counts",
            )
            key = "baseline" if row["role"] == "baseline" else method
            job = (key, block, row["split"], row["seed"])
            result = (n, details["exact"], correct_bits, row["score"], row["checkpoint"])
            check(grouped.setdefault(job, result) == result, "repeated baseline differs")
    for (name, _, split, _), (n, exact, correct, score, _) in grouped.items():
        item = totals.setdefault(name, {}).setdefault(
            split, {"jobs": 0, "circuits": 0, "exact": 0, "bits": 0, "correct": 0, "loss": 0.0}
        )
        item["jobs"] += 1
        item["circuits"] += n
        item["exact"] += exact
        item["bits"] += n * 8
        item["correct"] += correct
        item["loss"] += score
    for settings in totals.values():
        for item in settings.values():
            item["loss"] /= item["jobs"]
    return totals


def check_table(root, path, verify=False):
    stats = performance(root)
    if verify or path.exists():
        check(read(path) == stats, "functional performance differs")
    else:
        atomic(path, stats)
    return stats


def run(root, folder, arm, verify=False):
    from arx.audit import replay

    replay(root, arm)
    if not verify:
        import torch

        torch.set_num_threads(1)
        folder.mkdir(parents=True, exist_ok=True)
    selected = read(root / "artifacts.json")[arm]["weights"]
    rows = read(root / "traces" / (arm + ".json"))["rows"]
    result = {}
    for row in rows:
        key = row["id"]
        if key not in selected:
            continue
        dest = folder / (key + ".v")
        if verify:
            logged = read(folder / "truth.json")[key]
            traces, words = logged["traces"], logged["outputs"]
        else:
            traces, words = decode(root, row)
        raw = program(words)
        if dest.exists() or verify:
            check(dest.read_bytes() == raw, "altered circuit")
        else:
            atomic(dest, raw)
        truth = [expected(t) for t in traces]
        stats = simulate(raw, truth)
        check(
            stats["outputs"] == words
            and stats["exact"] == row["details"]["exact"]
            and stats["correct_bits"] / stats["input_checks"]
            == row["details"]["truth_table_accuracy"],
            "simulation and measured truth counts differ",
        )
        result[key] = {
            **stats,
            "traces": traces,
            "verilog_sha256": digest(raw),
            "checkpoint": row["checkpoint"],
        }
        print(
            key,
            stats["exact"],
            "of",
            len(truth),
            "circuits",
            stats["correct_bits"],
            "of",
            stats["input_checks"],
            "bits",
            flush=True,
        )
    check(len(result) == 4, "expected two original and two shifted receipts")
    if verify or (folder / "truth.json").exists():
        check(read(folder / "truth.json") == result, "truth record changed")
    else:
        atomic(folder / "truth.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("study", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--campaign", default="r000-arx")
    p.add_argument("--verify", action="store_true", help="compile saved circuits without PyTorch")
    p.add_argument(
        "--table", type=Path, help="also write or verify the circuit counts for all seeds"
    )
    args = p.parse_args()
    run(args.study, args.output, args.campaign, args.verify)
    if args.table:
        check_table(args.study, args.table, args.verify)
