"""Intervene on one decision, then use a common memory-free continuation.

The simulator is a diagnostic, with its own study seed and no input from model outcomes.
Call with --verify to rederive every proposal, nomination and paired score independently
from the archived plan. No proposal or final process uses a learned language model here.
"""

from __future__ import annotations

import argparse
import copy
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import atomic, check, digest, encode, read, seed_of, source_id  # noqa: E402
from arx.contract import decision, validate  # noqa: E402
from arx.metrics import interval  # noqa: E402
from arx.policy import diverse, proposal, select, winner  # noqa: E402
from arx.tasks import simulate  # noqa: E402


def value(plan, recipe, seed, split, units):
    q = plan["protocol"]["quantum"]
    return simulate(
        {"recipe": recipe, "seed": seed, "split": split, "quantum": q, "end": units * q}
    )[0]


def setup(blocks, seed):
    plan = read(ROOT / "examples/simulator/plan.json")
    base = read(ROOT / plan["scope"]["file"])
    validate(plan, base)
    return {
        "plan": plan,
        "base": base,
        "controller": source_id(),
        "experiment": digest(Path(__file__).read_bytes()),
        "seed": seed,
        "blocks": blocks,
    }


def calibration(spec):
    plan, base, seed = spec["plan"], spec["base"], spec["seed"]
    bank = []
    for i in range(plan["protocol"]["history"]):
        recipe = base if i == 0 else diverse(plan, base, i - 1, seed)
        run_seed = seed_of(seed, "prior", i)
        bank.append(
            dict(
                recipe=recipe,
                id=f"h{i}",
                split="dev",
                seed=run_seed,
                short=value(plan, recipe, run_seed, "dev", 1),
                score=value(plan, recipe, run_seed, "dev", 2),
            )
        )
    return bank


def advance(spec, rows, bank, seed, remember=False):
    plan, base = spec["plan"], spec["base"]
    i = len(rows) - 2
    kind = "arx" if remember else "schedule"
    offer = proposal(plan, base, rows, bank, kind, seed, i)
    rng = random.Random(seed_of(seed, i, "rank"))
    response = {"logits": [rng.random() for _ in range(8)], "tokens": 0}
    chosen = select(plan, base, rows, bank, kind, {}, offer, response)
    action = chosen["action"]
    parent = next(r for r in rows if r["id"] == chosen["parent"])
    init = seed_of(seed, i, "replicate") if action == "replicate" else seed
    if action == "extend":
        init = parent["seed"]
    units = 2 if action == "extend" else 1
    recipe = chosen["recipe"]
    return {
        "id": f"s{i + 2:03d}",
        "action": action,
        "parent": parent["id"],
        "stopped": chosen["stopped"],
        "recipe": recipe,
        "seed": init,
        "split": "dev",
        "score": value(plan, recipe, init, "dev", units),
        "proposal": digest(offer),
    }


def finish(spec, rows, seed, first):
    history = rows + [first]
    for _ in range(len(history) - 2, spec["plan"]["budget"]["search"]):
        history.append(advance(spec, history, [], seed))
    top = winner(spec["plan"], history, [], "schedule")
    return {
        "step": first,
        "nomination": top["id"],
        "recipe": top["recipe"],
        "path": digest(history),
    }


def block(spec, number, bank):
    plan, base = spec["plan"], spec["base"]
    seed = seed_of(spec["seed"], number, "screen")
    rows = [
        dict(
            id=f"s{i:03d}",
            action="baseline",
            recipe=base,
            seed=seed,
            split="dev",
            score=value(plan, base, seed, "dev", 1),
        )
        for i in (0, 1)
    ]
    permuted = copy.deepcopy(bank)
    rng = random.Random(seed_of(spec["seed"], number, "shuffle"))
    scores = [(r["short"], r["score"]) for r in bank]
    rng.shuffle(scores)
    for item, (short, long) in zip(permuted, scores):
        item.update(short=short, score=long)
    offers = []
    for position in range(plan["budget"]["search"]):
        reference = advance(spec, rows, [], seed)
        actual = advance(spec, rows, bank, seed, True)
        placebo = advance(spec, rows, permuted, seed, True)
        # Intervene only at this step. Preserve the actual move when ablating its pruning.
        variants = {"recall": actual, "permuted": placebo}
        if actual["stopped"]:
            variants["no_stop"] = {**actual, "stopped": []}
        cases = {k: finish(spec, rows, seed, v) for k, v in variants.items()}
        offers.append({"slot": position, "prefix": digest(rows), "cases": cases})
        rows.append(reference)
    nominated = winner(plan, rows, [], "schedule")
    for point in offers:
        point["cases"]["hidden"] = {
            "step": rows[point["slot"] + 2],
            "recipe": nominated["recipe"],
            "nomination": nominated["id"],
            "path": digest(rows),
        }
    return {"block": number, "seed": seed, "prefixes": offers}


def score_block(spec, record):
    """Score immutable nominations only after the entire alternative set is sealed."""
    plan, base = spec["plan"], spec["base"]
    p = plan["protocol"]
    recipes = {}
    for point in record["prefixes"]:
        for case in point["cases"].values():
            recipes[digest(case["recipe"])] = case["recipe"]
    tests = {}
    for identity, recipe in sorted(recipes.items()):
        paired = {"final": [], "transfer": []}
        for domain in paired:
            for i in range(p["seeds"]):
                seed = seed_of(spec["seed"], record["block"], "fresh", domain, i)
                paired[domain].append(
                    {
                        "seed": seed,
                        "baseline": value(plan, base, seed, domain, p["long"]),
                        "candidate": value(plan, recipe, seed, domain, p["long"]),
                    }
                )
        result = decision(plan, paired)
        main, shift = (result["settings"][s]["mean_gain"] for s in paired)
        tests[identity] = {
            "pairs": paired,
            "verdict": result["verdict"],
            "gain": (main + shift) / 2,
            "selected": (main + shift) / 2 if result["verdict"] == "promote" else 0.0,
            "harmful": main > 0 and shift < 0,
        }
    return tests


def summarize(frozen, tests):
    groups = defaultdict(list)
    actions = Counter()
    for record, test in zip(frozen["blocks"], tests):
        for point in record["prefixes"]:
            variants = point["cases"]
            actual = variants["recall"]
            action = actual["step"]["action"]
            actions[action] += 1
            labels = [(action, "hidden"), ("all", "hidden"), ("vs_permuted", "permuted")]
            if "no_stop" in variants:
                labels.append(("stop", "no_stop"))
            for key, reference in labels:
                other = variants[reference]
                raw, control = (test[digest(v["recipe"])] for v in (actual, other))
                fields = ("recipe", "action", "stopped", "parent")
                groups[key].append(
                    {
                        "block": record["block"],
                        "move": any(actual["step"][f] != other["step"][f] for f in fields),
                        "change": actual["recipe"] != other["recipe"],
                        "raw": raw["gain"] - control["gain"],
                        "selected": raw["selected"] - control["selected"],
                    }
                )
    summary = {}
    for key, panel in groups.items():
        per_block = defaultdict(list)
        for r in panel:
            per_block[r["block"]].append(r["raw"])
        summary[key] = {
            "positions": len(panel),
            "moves_changed": sum(p["move"] for p in panel),
            "nominations_changed": sum(p["change"] for p in panel),
            "better": sum(p["raw"] > 0 for p in panel),
            "worse": sum(p["raw"] < 0 for p in panel),
            "deployed_better": sum(p["selected"] > 0 for p in panel),
            "deployed_worse": sum(p["selected"] < 0 for p in panel),
            "mean_selected": statistics.fmean(p["selected"] for p in panel),
            "raw_block_means": interval([statistics.fmean(xs) for xs in per_block.values()]),
        }
    return {
        "by_action": summary,
        "recall_actions": dict(actions),
        "distinct_tests": sum(map(len, tests)),
    }


def experiment(folder, blocks=12, seed=177043, verify=False):
    start = time.monotonic()
    spec = setup(blocks, seed)
    bank = calibration(spec)
    directory = Path(folder)
    records = []
    if not verify:
        directory.mkdir(parents=True, exist_ok=True)
    for i in range(spec["blocks"]):
        path = directory / f"prefixes-{i:03d}.json"
        if path.is_file() and not verify:
            item = read(path)
            check(
                item["spec"] == digest(spec) and digest(item["block"]) == item["digest"],
                "prefix drift",
            )
            records.append(item["block"])
            continue
        record = block(spec, i, bank)
        item = {"spec": digest(spec), "block": record, "digest": digest(record)}
        if path.is_file() or verify:
            check(encode(item) == encode(read(path)), "intervention differs at block " + str(i))
        else:
            atomic(path, item)
        print(f"sealed development block {i}", flush=True)
        records.append(record)
    frozen = {"spec": spec, "prior": bank, "heads": [digest(r) for r in records]}
    seal = directory / "freeze.json"
    if seal.exists() or verify:
        check(frozen == read(seal), "changed freeze")
    else:
        atomic(seal, frozen)
    tests = [score_block(spec, r) for r in records]
    outcome = {
        "seal": digest(frozen),
        "tests": tests,
        "summary": summarize({"blocks": records}, tests),
    }
    results = directory / "outcomes.json"
    if results.is_file() or verify:
        check(encode(read(results)) == encode(outcome), "changed outcome")
    else:
        atomic(results, outcome)
    print(encode(outcome["summary"]))
    print(f"Elapsed {time.monotonic() - start:.4f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--blocks", type=int, default=12)
    parser.add_argument("--seed", type=int, default=177043)
    parser.add_argument("--verify", action="store_true")
    arguments = parser.parse_args()
    experiment(**vars(arguments))
