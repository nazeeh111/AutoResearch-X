"""Build and independently check the paired decoder release from frozen evidence."""

import argparse
import math
from collections import Counter
from statistics import fmean

from arx.common import check, digest, read
from arx.contract import patch, snapshot
from scripts.reference_forward import evaluate, source_text
from study import decoders as d
from study.records import encode, write
from study.sources import ROOT


def jobs(task, records):
    name = records["spec"]["tasks"][task]["plan"]["evaluator"]
    return [r for r in records["jobs"] if r["task"] == name]


def spent(rows, quantum):
    """Physical worker totals. The independent forward pass runs on the host."""
    result = Counter()
    for r in rows:
        cost = r["cost"]
        for k in (
            "training_s",
            "evaluation_s",
            "inference_s",
            "memory_s",
            "overhead_s",
            "wall_s",
            "usd",
            "calls",
        ):
            result[k] += cost[k]
        result["reference_s"] += r.get("reference", {}).get("wall_s", 0)
        result["training_units"] += (r["end"] - r["start"]) // quantum
        result["jobs"] += 1
        result["attempts"] += cost["attempts"]
    result["peak_worker_bytes"] = max(r["peak_rss_bytes"] for r in rows)
    return dict(result)


def price(arm, name, task, search, terminal, horizon, policy):
    """Counterfactual serial order. Prorate only if a paid prefix ends inside a recorded job."""
    extra = name == "longer-5"
    ledger = arm["ledger"]
    per = ledger["levels"]
    screen = 0.0
    units = segments = 0
    for r in search:
        if r["trial"] == -1:
            until = r["end"]
        else:
            if extra and r["seed"] != d.seed(task, "search", 0):
                continue
            until = min(r["end"], per[r["trial"]] * (2 if extra else 1) * horizon)
        if until <= r["start"]:
            continue
        segments += int(until < r["end"])
        screen += r["cost"]["wall_s"] * (until - r["start"]) / (r["end"] - r["start"])
        units += (until - r["start"]) // horizon
    check(units == 2 * ledger["search"] + 8, "inconsistent search bill")
    work = units
    seconds = screen + ledger["wall_ns"] / 1e9
    first = None
    for i in [-1, *arm["selected"]]:
        chosen = [r for r in terminal if r["trial"] == i]
        check(len(chosen) == 10, "incomplete paired trials")
        seconds += math.fsum(r["cost"]["wall_s"] + r["reference"]["wall_s"] for r in chosen)
        work += 480
        if policy["adopt"] == i:
            first = seconds
    check(work == 3542, "unequal decoder work")
    return {
        "work": work,
        "prorated_jobs": segments,
        "worker_and_controller_s": seconds,
        "policy_s": ledger["wall_ns"] / 1e9,
        "restricted_s": seconds if first is None else first,
        "target_s": (seconds if first is None else first) if policy["target"] else None,
    }


def panel(task, frozen, final):
    plan = frozen["spec"]["tasks"][task]["plan"]
    q = plan["protocol"]["quantum"] // 8
    screen, terminal = jobs(task, frozen), jobs(task, final)
    views = d.report(frozen[task], final[task])
    for name, value in views.items():
        value.update(price(frozen[task][name], name, task, screen, terminal, q, value))
    measures = {}
    for i in sorted({r["trial"] for r in terminal}):
        settings = {}
        for split in d.SETTINGS:
            group = [r for r in terminal if r["trial"] == i and r["split"] == split]
            check(len({r["seed"] for r in group}) == len(group) == 5, "missing seed")
            settings[split] = {"mean_loss": fmean(r["reference"]["loss"] for r in group)}
            if task == "rtl":
                count = sum(r["details"]["circuits"] for r in group)
                exact = sum(r["details"]["exact"] for r in group)
                settings[split].update(
                    circuits=count,
                    exact=exact,
                    truth_table_accuracy=fmean(r["details"]["truth_table_accuracy"] for r in group),
                )
        measures[str(i)] = settings
    exchange = views["exchange"]
    choice = exchange["adopt"]
    sample = choice if choice is not None else frozen[task]["exchange"]["selected"][0]
    released = {}
    for r in terminal:
        if (
            r["trial"] in (-1, sample)
            and r["seed"] == d.seed(task, "confirm", 0)
            and r["split"] == "final"
        ):
            released[str(r["trial"])] = r["checkpoint"]
    check(set(released) == {"-1", str(sample)}, "missing example pair")
    return {
        "policies": views,
        "results": measures,
        "sample": sample,
        "checkpoints": released,
        "search": spent(screen, q),
        "confirm": spent(terminal, q),
        "max_abs_disagreement": max(abs(r["reference"]["loss"] - r["score"]) for r in terminal),
    }


def inspect_state(raw, expected):
    """Before export, accept only the trainer's tensors with no auxiliary metadata."""
    from arx.common import decode

    size = int.from_bytes(raw[:8], "little")
    check(0 < size < 65536 and digest(raw) == expected, "checkpoint identity")
    hdr = decode(raw[8 : 8 + size])
    names = {k[2:] for k in hdr if k.startswith("w.")}
    check(
        names
        and set(hdr)
        == {"at", *(p + "." + k for k in names for p in ("w", "step", "exp_avg", "exp_avg_sq"))},
        "unexpected tensor",
    )
    check(all(v["dtype"] in ("I64", "F32") for v in hdr.values()), "unexpected precision")
    check(max(v["data_offsets"][1] for v in hdr.values()) == len(raw) - 8 - size, "trailing data")


def simulate_rtl(root, row, save):
    from scripts.rtl_check import decode, expected, program, simulate

    traces, words = decode(root, row)
    code = program(words)
    checked = simulate(code, list(map(expected, traces)))
    details = row["details"]
    check(
        checked["outputs"] == words
        and checked["exact"] == details["exact"]
        and checked["correct_bits"] / checked["input_checks"] == details["truth_table_accuracy"],
        "wrong circuit behavior",
    )
    path = root / "hdl" / ("trial-" + str(row["trial"]) + ".v")
    if save:
        write(path, code)
    check(path.read_bytes() == code, "changed circuit")
    print("simulated", row["trial"], checked["exact"], "of", checked["circuits"], "exact")


def release(*, save=False, rescore=False, rtl=False):
    if rescore or rtl:
        import torch

        torch.set_num_threads(1)
    root = d.PUBLIC
    frozen, search_id = d.run(root, "search", True)
    final, terminal_id = d.run(root, "confirm", True)
    replay = read(root / "replay.json")
    targets = read(root / "targets.json")
    check(
        replay["search"] == search_id == targets["search"]
        and replay["audit"] == digest((ROOT / "study/decoder_check.py").read_bytes()),
        "invalid decoder checks",
    )
    data = {
        "search": search_id,
        "confirm": terminal_id,
        "targets": digest(targets),
        "replay": digest(replay),
    }
    assets = {}
    for task in d.TASKS:
        spec = frozen["spec"]["tasks"][task]
        plan = spec["plan"]
        base = snapshot(plan, ROOT)
        check(base["blob"] == spec["blob"], "wrong editable base")
        data[task] = value = panel(task, frozen, final)
        text = source_text(task, ROOT / "work") if rescore else None
        if rescore:
            from study.decoder_check import targets as verify_sources

            check(
                verify_sources(task, frozen) == targets["targets"][task],
                "source fingerprint changed",
            )
        for key, outcome in final[task].items():
            if outcome["verdict"] != "promote":
                continue
            raw = patch(plan, base, spec["recipes"][int(key)]).encode()
            path = root / "patches" / f"{task}-{key}.patch"
            check(bool(raw), "empty patch")
            if save:
                write(path, raw)
            check(path.read_bytes() == raw, "altered diff")
            assets[str(path.relative_to(root))] = digest(raw)
        check(
            len(targets["targets"][task]) == 10 and replay["replay"][task]["trajectories"] == 98,
            "incomplete independent checks",
        )
        for i, h in value["checkpoints"].items():
            rows = [
                r
                for r in jobs(task, final)
                if r["trial"] == int(i)
                and r["split"] == "final"
                and r["seed"] == d.seed(task, "confirm", 0)
            ]
            check(len(rows) == 1, "unexpected checkpoint selection")
            row = rows[0]
            check(len(h) == 64 and all(c in "0123456789abcdef" for c in h), "invalid checkpoint")
            path = root / "checkpoints" / (h + ".safetensors")
            if save:
                raw = (d.LOCAL / "private" / f"{task}-confirm-{i}" / path.name).read_bytes()
                inspect_state(raw, h)
                write(path, raw)
            raw = path.read_bytes()
            inspect_state(raw, h)
            assets[str(path.relative_to(root))] = h
            if rescore:
                ref = evaluate(raw, task, row["seed"], "final", row["recipe"]["activation"], text)
                check(
                    ref["targets"] == row["reference"]["targets"]
                    and abs(ref["loss"] - row["reference"]["loss"]) < 2e-5,
                    "changed checkpoint score",
                )
                print("rescored", task, i, h, ref)
            if task == "rtl" and rtl:
                simulate_rtl(root, row, save)
    check(
        set(assets)
        == {
            str(p.relative_to(root))
            for folder in ("patches", "checkpoints")
            for p in (root / folder).iterdir()
        },
        "unexpected release artifact",
    )
    data["assets"] = assets
    path = root / "summary.json"
    if save:
        write(path, encode(data))
    check(encode(data) == path.read_bytes(), "changed decoder summary")
    print(len(assets), "decoder artifacts verified")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--export", action="store_true", help="write release from this study's private run"
    )
    p.add_argument("--rescore", action="store_true", help="rerun the independent forward pass")
    p.add_argument(
        "--rtl", action="store_true", help="decode saved weights and execute simulated Verilog"
    )
    a = p.parse_args()
    release(save=a.export, rescore=a.rescore, rtl=a.rtl)
