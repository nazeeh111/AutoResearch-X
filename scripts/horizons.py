"""Blinded development forecasts followed by a separate paired ordering diagnostic."""

from __future__ import annotations

import argparse
import itertools
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import check_job, replay  # noqa: E402
from arx.common import atomic, check, digest, read  # noqa: E402
from arx.ledger import Ledger  # noqa: E402
from arx.metrics import interval  # noqa: E402
from arx.policy import forecast  # noqa: E402
from arx.study import campaign_names, paired_jobs, prior_rows  # noqa: E402

ORDERS = list(itertools.permutations(range(5), 2))
COSTS = {"prior": 0, "short": 32, "corrected": 32, "replicate": 64, "extend": 64, "long": 192}
CONTRASTS = [
    ("corrected", "short"),
    ("extend", "replicate"),
    ("extend", "short"),
    ("replicate", "short"),
    ("long", "extend"),
]


def extract(source, *, targets):
    """The prediction path supplies only the original development curve to the rules."""
    header = read(source / "study.json")
    plan = header["plan"]
    p = plan["protocol"]
    check(
        plan["evaluator"] == "nanochat"
        and (p["quantum"], p["long"], p["seeds"]) == (32, 6, 5)
        and plan["objective"]["direction"] == "min",
        "unexpected byte study",
    )
    frozen = read(source / "freeze.json")
    check(frozen["study"] == digest(header), "unexpected freeze")
    blocks = {str(i): {} for i in range(header["repeats"])}
    ignored = []
    for name, block, _ in campaign_names(header):
        entry = frozen["campaigns"][name]
        recipe = entry["recipe"]
        ledger = Ledger(source, name, digest(header))
        if not entry["candidate"] or ledger.failed:
            ignored.append(name)
            continue
        observed = ledger.rows[entry["count"] :]
        pool = blocks[str(block)]
        for row, (key, role, job) in zip(observed, paired_jobs(header, block, recipe), strict=True):
            check(
                row["id"] == key and row["seal"] == digest(frozen) and row["role"] == role,
                "broken assignment",
            )
            check_job(row, job)
            if not targets and row["split"] != "final":
                continue
            if not targets:
                check(
                    [v[0] for v in row["curve"]] == [32, 64, 96, 128, 160, 192],
                    "missing development checks",
                )
                value = [v[1] for v in row["curve"]]
            else:
                value = row["score"]
            item = pool.setdefault(digest(row["recipe"]), {"recipe": row["recipe"]})
            ids = item.setdefault(row["split"], {})
            index = int(key.split("-")[1])
            check(ids.setdefault(index, value) == value, "inconsistent duplicates")
    return header, digest(frozen), blocks, ignored


def predict(plan, bank, item):
    recipe, values = item["recipe"], item["final"]
    prior = forecast(plan, recipe, bank)
    result = []
    for i, j in ORDERS:
        short = -values[i][0]
        result.append(
            {
                "prior": prior,
                "short": short,
                "corrected": forecast(plan, recipe, bank, short),
                "replicate": (short - values[j][0]) / 2,
                "extend": -values[i][1],
                "long": -values[i][-1],
            }
        )
    return result


def predictions(source):
    header, seal, blocks, skipped = extract(source, targets=False)
    bank = prior_rows(Ledger(source, "history", digest(header)))
    return {
        "algorithm": digest(Path(__file__).read_bytes()),
        "seal": seal,
        "excluded_campaigns": skipped,
        "updates": COSTS,
        "seed_orders": [list(order) for order in ORDERS],
        "blocks": {
            i: {k: predict(header["plan"], bank, item) for k, item in pool.items()}
            for i, pool in blocks.items()
        },
    }


def alignment(proposals, labels, split):
    totals = {}
    for idx, pool in proposals.items():
        check(pool.keys() == labels[idx].keys(), "different portfolios")
        points = []
        ties = 0
        for left, right in itertools.combinations(sorted(pool), 2):
            for j, ab in enumerate(ORDERS):
                held = [s for s in range(5) if split == "transfer" or s not in ab]
                target = statistics.fmean(
                    labels[idx][right][split][k] - labels[idx][left][split][k] for k in held
                )
                if abs(target) <= 1e-12:
                    ties += 1
                    continue
                outcome = {}
                for rule in COSTS:
                    diff = pool[left][j][rule] - pool[right][j][rule]
                    outcome[rule] = 0.5 if abs(diff) <= 1e-12 else float(diff * target > 0)
                points.append(outcome)
        n = len(points)
        stats = {"distinct": len(pool), "target_ties": ties, "comparisons": n}
        if n:
            stats["accuracy"] = {r: statistics.fmean(x[r] for x in points) for r in COSTS}
            stats["contrasts"] = {}
            for a, b in CONTRASTS:
                change = [x[a] - x[b] for x in points]
                stats["contrasts"][a + "-" + b] = {
                    "accuracy": statistics.fmean(change),
                    "improved": sum(v > 0 for v in change) / n,
                    "worsened": sum(v < 0 for v in change) / n,
                }
        totals[idx] = stats
    usable = [r for r in totals.values() if r["comparisons"]]
    return {
        "blocks": totals,
        "accuracy": {r: interval([x["accuracy"][r] for x in usable]) for r in COSTS},
        "contrasts": {
            a + "-" + b: {
                field: interval([x["contrasts"][a + "-" + b][field] for x in usable])
                for field in ("accuracy", "improved", "worsened")
            }
            for a, b in CONTRASTS
        },
    }


def run(source, out, *, verify=False, freeze_only=False):
    output = out / "predictions.json"
    pred = predictions(source)
    if not verify and not output.exists():
        atomic(output, pred)
    check(read(output) == pred, "forecast disagreement")
    if freeze_only:
        return digest(pred)
    replay(source)
    _, seal, targets, missing = extract(source, targets=True)
    check(
        seal == pred["seal"] and missing == pred["excluded_campaigns"],
        "inconsistent scoring inputs",
    )
    results = {"prediction_sha256": digest(pred)}
    for setting in ("final", "transfer"):
        results[setting] = alignment(pred["blocks"], targets, setting)
    path = out / "outcomes.json"
    if not verify and not path.exists():
        atomic(path, results)
    check(read(path) == results, "ordering accuracy changed")
    return digest(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    print(run(args.source, args.out, verify=args.verify, freeze_only=args.freeze_only))
