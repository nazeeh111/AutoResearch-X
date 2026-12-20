"""Common-block estimates for the primary panel, without imputing an interrupted campaign."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.common import check  # noqa: E402
from arx.contract import POLICIES  # noqa: E402
from arx.metrics import interval  # noqa: E402

# In each contrast the coefficients apply within block before resampling.
FACTORS = {
    "recall": {"arx": 0.5, "memory": 0.5, "schedule": -0.5, "fixed": -0.5},
    "schedule": {"arx": 0.5, "schedule": 0.5, "memory": -0.5, "fixed": -0.5},
    "interaction": {"arx": 1, "memory": -1, "schedule": -1, "fixed": 1},
}


def factorial(blocks, limit):
    """Sensitivity to the observation rule. Only scheduled availability uses zeros."""
    policies = set(FACTORS["recall"])
    complete = {i: b for i, b in blocks.items() if all("quality" in b[m] for m in policies)}
    output = {}
    for name, sample in (("four_complete", complete), ("scheduled", blocks)):
        responses = {}
        for i, b in sample.items():
            scores = {}
            for m in sorted(policies):
                item = b[m]
                measured = "quality" in item
                available = measured and item["cost"]["wall_s"] <= limit
                target = item.get("time_to_target_s")
                hit = available and target is not None and target <= limit
                scores[m] = {
                    "gain": item["gain"] if available or name == "four_complete" else 0.0,
                    "target_hit": int(hit),
                    "capped_wait_s": target if hit else limit,
                }
                if name == "four_complete":
                    scores[m]["raw_gain"] = item["raw_gain"]
            responses[i] = scores
        metrics = ["gain", "target_hit", "capped_wait_s"]
        if name == "four_complete":
            metrics.append("raw_gain")
        effects = {}
        for label, weights in FACTORS.items():
            by_block = {
                str(i): {
                    metric: math.fsum(c * b[m][metric] for m, c in weights.items())
                    for metric in metrics
                }
                for i, b in responses.items()
            }
            effects[label] = {
                "blocks": by_block,
                **{metric: interval([v[metric] for v in by_block.values()]) for metric in metrics},
            }
        output[name] = {"blocks": list(sample), "effects": effects}
    return output


def balanced(data, header):
    policies = header["policies"]
    check(set(policies) == set(POLICIES) and len(policies) == 7, "expected the seven-policy panel")
    cap = header["plan"]["budget"]["seconds"]
    blocks = {i: {} for i in range(header["repeats"])}
    for r in data["campaigns"]:
        i, m = r["block"], r["method"]
        check(i in blocks and m in policies and m not in blocks[i], "duplicate or unexpected arm")
        blocks[i][m] = r
    check(all(set(b) == set(policies) for b in blocks.values()), "missing scheduled arm")
    missing = [r["campaign"] for b in blocks.values() for r in b.values() if "quality" not in r]
    whole = {i: b for i, b in blocks.items() if all("quality" in r for r in b.values())}
    method, effects = {}, {}
    for m in policies:
        rows = [b[m] for b in whole.values()]
        hits = [r["time_to_target_s"] for r in rows if r["time_to_target_s"] is not None]
        waits = [
            min(cap, r["time_to_target_s"]) if r["time_to_target_s"] is not None else cap
            for r in rows
        ]
        method[m] = {
            "complete": len(rows),
            "promotions": sum(r["verdict"] == "promote" for r in rows),
            "hit_target": len(hits),
            "target_time_if_hit": interval(hits),
            "capped_wait_s": interval(waits),
            "wall": interval([r["cost"]["wall_s"] for r in rows]),
            **{
                k: interval([r[k] for r in rows])
                for k in ("quality", "gain", "raw_gain", "gain_per_hour")
            },
        }
    contrasts = dict(FACTORS)
    for left in ("arx", "memory", "schedule"):
        for right in (
            ("schedule", "memory", "greedy", "tpe", "openevolve", "fixed")
            if left == "arx"
            else ("fixed",)
        ):
            contrasts[left + "-" + right] = {left: 1, right: -1}
    for key, coeff in contrasts.items():
        effects[key] = {
            "coefficients": coeff,
            **{
                metric: interval(
                    [math.fsum(c * b[m][metric] for m, c in coeff.items()) for b in whole.values()]
                )
                for metric in ("gain", "raw_gain", "gain_per_hour")
            },
        }
    return {
        "blocks": list(whole),
        "incomplete_campaigns": missing,
        "deadline_s": cap,
        "factorial": factorial(blocks, cap),
        "methods": method,
        "effects": effects,
    }
