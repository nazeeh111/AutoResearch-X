"""Validate an operator's plan, then reduce repository access to one reviewed Git blob."""

from __future__ import annotations

import difflib
import json
import math
import re
import subprocess
from pathlib import Path, PurePosixPath

from .common import check, decode, digest, encode, number

POLICIES = ("greedy", "tpe", "openevolve", "fixed", "memory", "schedule", "arx")
NEURAL = {"nanochat", "trace-rtl"}
NAMES = NEURAL | {"routing", "compression", "simulator", "external"}


def keys(obj, expected, name):
    check(isinstance(obj, dict) and set(obj) == set(expected.split()), f"invalid {name} fields")


def valid_recipe(task, recipe):
    if task in NEURAL:
        keys(recipe, "lr activation anneal beta2 decay warmup", "training recipe")
        check(
            recipe["activation"] in ("silu", "relu2")
            and number(recipe["lr"], 1e-6, 0.1)
            and number(recipe["beta2"], 0.5, 0.99999)
            and number(recipe["anneal"], 0, 1)
            and number(recipe["decay"], 0, 1)
            and type(recipe["warmup"]) is int
            and 0 <= recipe["warmup"] <= 100000,
            "unsafe training option",
        )
    elif task == "routing":
        keys(recipe, "future depot passes", "routing recipe")
        check(
            type(recipe["passes"]) is int
            and 0 <= recipe["passes"] <= 10
            and all(number(recipe[k], -5, 5) for k in ("future", "depot")),
            "routing bounds",
        )
    elif task == "compression":
        keys(recipe, "level window memory strategy", "compression recipe")
        for key, (low, high) in dict(
            level=(0, 9), window=(9, 15), memory=(1, 9), strategy=(0, 4)
        ).items():
            check(type(recipe[key]) is int and low <= recipe[key] <= high, "compression bounds")
    elif task == "simulator":
        keys(recipe, "speed stability mix", "simulation recipe")
        check(all(number(v, 0, 5) for v in recipe.values()), "simulation bounds")


def validate(plan, base):
    keys(plan, "name scope objective evaluator hardware budget protocol", "plan")
    check(
        isinstance(plan["name"], str) and re.fullmatch("[A-Za-z0-9 -]{1,64}", plan["name"]), "name"
    )
    check(plan["evaluator"] in NAMES, "unknown evaluator")
    obj, hw, scope = plan["objective"], plan["hardware"], plan["scope"]
    keys(obj, "metric direction target margin", "objective")
    check(
        isinstance(obj["metric"], str)
        and re.fullmatch("[a-zA-Z0-9_ -]{1,40}", obj["metric"])
        and obj["direction"] in ("min", "max")
        and number(obj["target"])
        and number(obj["margin"], 0),
        "objective",
    )
    keys(hw, "device threads", "hardware")
    check(
        hw["device"] in ("cpu", "cuda", "mps")
        and type(hw["threads"]) is int
        and 1 <= hw["threads"] <= 128,
        "hardware",
    )
    check(plan["evaluator"] in NEURAL | {"external"} or hw["device"] == "cpu", "CPU evaluator")
    keys(scope, "file fields", "scope")
    safe_path(scope["file"])
    check(
        not scope["file"].endswith(".py") or plan["evaluator"] == "external",
        "Python literals require a trusted external evaluator",
    )
    fields = scope["fields"]
    check(isinstance(fields, dict) and 1 <= len(fields) <= 32, "empty edit scope")
    check(isinstance(base, dict) and len(encode(base)) < 65536, "recipe size")
    valid_recipe(plan["evaluator"], base)
    for key, options in fields.items():
        check(
            key in base
            and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,47}", key)
            and isinstance(options, list)
            and 2 <= len(options) <= 128,
            "unknown edit field",
        )
        check(
            len(set(map(encode, options))) == len(options)
            and encode(base[key]) in map(encode, options),
            "duplicate option or missing baseline",
        )
        for value in options:
            check(
                number(value)
                or type(value) is bool
                or (isinstance(value, str) and len(value) <= 256 and value.isprintable()),
                "edit type",
            )
            valid_recipe(plan["evaluator"], {**base, key: value})
    check(math.prod(map(len, fields.values())) <= 10**15, "space too large")
    budget, protocol = plan["budget"], plan["protocol"]
    keys(budget, "search seconds reserve_seconds hourly_usd proposal_usd max_usd", "budget")
    keys(protocol, "quantum long seeds history", "protocol")
    for val, lo, hi in (
        (protocol["quantum"], 1, 10**6),
        (protocol["long"], 3, 10000),
        (protocol["seeds"], 5, 100),
        (protocol["history"], 0, 256),
        (budget["search"], 1, 10000),
    ):
        check(type(val) is int and lo <= val <= hi, "phase limit")
    check(
        number(budget["seconds"], 0.01, 604800)
        and number(budget["reserve_seconds"], 0.001)
        and budget["reserve_seconds"] < budget["seconds"],
        "confirmation time reserve",
    )
    for key in ("hourly_usd", "proposal_usd", "max_usd"):
        check(number(budget[key], 0, 1e7), "negative or invalid price")
    check(ceiling(plan) <= budget["max_usd"], "dollar ceiling cannot cover declared limits")
    return plan


def ceiling(plan):
    b = plan["budget"]
    return b["seconds"] * b["hourly_usd"] / 3600 + b["proposal_usd"] * b["search"]


def safe_path(name):
    check(
        isinstance(name, str)
        and re.fullmatch(r"[\w./-]+\.(?:json|py)", name)
        and not name.startswith(("-", "/"))
        and len(name) < 256,
        "unsafe scope path",
    )
    path = PurePosixPath(name)
    check(
        str(path) == name and all(not part.startswith(".") for part in path.parts),
        "unsafe scope path",
    )


def decode_recipe(plan, raw):
    if plan["scope"]["file"].endswith(".py"):
        from .literals import literals

        check(
            plan["evaluator"] == "external", "Python literals require a trusted external evaluator"
        )
        return literals(raw, plan["scope"]["fields"])
    return decode(raw)


def snapshot(plan, repository, revision="HEAD"):
    """Never execute the input checkout, Git filters, submodules or candidate scripts."""
    path = plan["scope"]["file"]
    safe_path(path)
    check(
        not path.endswith(".py") or plan["evaluator"] == "external",
        "Python literals require a trusted external evaluator",
    )
    check(re.fullmatch(r"HEAD|[0-9a-f]{40,64}", revision), "use HEAD or a full commit")

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(Path(repository).resolve()), *args]
        )

    sha = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    entry = git("ls-tree", "-z", sha, "--", path).decode()
    check(
        entry.startswith("100644 blob ") and entry.endswith("\t" + path + "\0"),
        "expected a tracked regular non-executable file",
    )
    oid = entry.split()[2]
    check(int(git("cat-file", "-s", oid)) < 65536, "oversize recipe")
    raw = git("cat-file", "blob", oid).decode("utf-8")
    check(raw.endswith("\n") and "\r" not in raw, "use LF with final newline for portable diffs")
    base = decode_recipe(plan, raw)
    validate(plan, base)
    return {"commit": sha, "blob": oid, "raw": raw, "recipe": base, "sha256": digest(raw.encode())}


def enforce(plan, base, candidate):
    check(isinstance(candidate, dict) and candidate.keys() == base.keys(), "candidate fields")
    for key, v in candidate.items():
        allowed = plan["scope"]["fields"].get(key, [base[key]])
        check(encode(v) in map(encode, allowed), f"out-of-scope edit to {key}")
    valid_recipe(plan["evaluator"], candidate)


def patch(plan, repo, recipe):
    enforce(plan, repo["recipe"], recipe)
    if encode(recipe) == encode(repo["recipe"]):
        return ""
    path = plan["scope"]["file"]
    if path.endswith(".py"):
        from .literals import replace

        after = replace(repo["raw"], plan["scope"]["fields"], recipe)
    else:
        after = json.dumps(recipe, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return "".join(
        difflib.unified_diff(
            repo["raw"].splitlines(True), after.splitlines(True), "a/" + path, "b/" + path
        )
    )


def gain(plan, base_score, new_score):
    return (base_score - new_score) * (1 if plan["objective"]["direction"] == "min" else -1)


def target_met(plan, score):
    return gain(plan, plan["objective"]["target"], score) >= 0


def decision(plan, pairs):
    """Require a positive practical gain at every paired seed in both settings."""
    n = plan["protocol"]["seeds"]
    check(set(pairs) == {"final", "transfer"}, "missing setting")
    result = {}
    promote = True
    for split, rows in pairs.items():
        check(len(rows) == n and len({r["seed"] for r in rows}) == n, "missing or duplicate pair")
        vals = [gain(plan, r["baseline"], r["candidate"]) for r in rows]
        result[split] = {
            "gains": vals,
            "mean_gain": math.fsum(vals) / n,
            "lower_median": min(vals),
            "baseline": math.fsum(r["baseline"] for r in rows) / n,
            "candidate": math.fsum(r["candidate"] for r in rows) / n,
        }
        promote &= min(vals) > plan["objective"]["margin"]
    chosen = "candidate" if promote else "baseline"
    scores = [v[chosen] for v in result.values()]
    return {
        "verdict": "promote" if promote else "retain",
        "settings": result,
        "selected_mean": math.fsum(scores) / len(scores),
        "target_met": all(target_met(plan, v) for v in scores),
        "median_bound_coverage": 1 - 0.5**n,
    }
