"""All policies receive development observations only. Scores here are utilities (higher wins)."""

from __future__ import annotations

import itertools
import math
import random
import statistics
import sys
from pathlib import Path

from .common import check, digest, encode, seed_of
from .contract import enforce, gain


def diverse(plan, base, i, seed):
    """Seeded balanced sweeps, each marginal visits all of its levels."""
    out = base.copy()
    for key, values in sorted(plan["scope"]["fields"].items()):
        vals = list(values)
        random.Random(seed_of(seed, key, i // len(vals))).shuffle(vals)
        out[key] = vals[i % len(vals)]
    return out


def distance(a, b):
    return sum(encode(a[k]) != encode(b[k]) for k in a)


def nearest(recipe, bank, count=4):
    return sorted(bank, key=lambda row: (distance(recipe, row["recipe"]), row["id"]))[:count]


def forecast(plan, recipe, bank, short=None):
    """Local estimate of mature utility, with a correction from this run's residual."""
    if not bank:
        return short or 0.0
    rows = nearest(recipe, bank)
    weights = [2.0 ** (-distance(row["recipe"], recipe)) for row in rows]

    def estimate(key):
        return math.fsum(w * gain(plan, 0, r[key]) for w, r in zip(weights, rows)) / sum(weights)

    long = estimate("score")
    if short is None:
        return long
    # A high short score alone may not persist. Shrink its residual.
    return long + 0.6 * (short - estimate("short"))


def tpe_score(recipe, observations, fraction, prior):
    """Categorical Parzen density ratio with symmetric pseudocounts."""
    if len(observations) < 3:
        return 0.0
    ranked = sorted(observations, key=lambda p: p[1], reverse=True)
    n = max(1, math.ceil(fraction * len(ranked)))
    good, bad = ranked[:n], ranked[n:]

    def mass(items, key):
        return sum(encode(x[key]) == encode(recipe[key]) for x, _ in items)

    return sum(math.log((mass(good, k) + prior) / (mass(bad, k) + prior)) for k in recipe)


def tune_tpe(plan, bank):
    """Select smoothing and good fraction by held-out pair ordering in the prior bank."""
    grid = [(f, a) for f in (0.25, 0.4, 0.5) for a in (0.25, 1.0, 2.0)]
    scores = []
    # Fixed cap on calibration work, documented and charged to the study.
    sample = bank[:16]
    for fraction, prior in grid:
        hits = []
        for left, right in itertools.combinations(sample, 2):
            others = [
                (r["recipe"], gain(plan, 0, r["short"])) for r in sample if r not in (left, right)
            ]
            delta = tpe_score(left["recipe"], others, fraction, prior) - tpe_score(
                right["recipe"], others, fraction, prior
            )
            actual = gain(plan, right["score"], left["score"])
            hits.append(0.5 if not actual * delta else float(actual * delta > 0))
        scores.append(sum(hits))
    best = scores.index(max(scores))
    return {
        "fraction": grid[best][0],
        "prior": grid[best][1],
        "pair_hits": scores,
        "pairs": len(sample) * (len(sample) - 1) // 2,
    }


def population(rows, plan, seed, lib):
    """Replay OpenEvolve's actual archive and island sampling to recover the parent."""
    check(lib is not None, "use scripts/prepare.py archive and --population work/population")
    if str(Path(lib).resolve()) not in sys.path:
        sys.path.insert(0, str(Path(lib).resolve()))
    from openevolve.config import DatabaseConfig
    from openevolve.database import Program, ProgramDatabase

    from .population import ordered_database

    for name in ("openevolve.config", "openevolve.database", "openevolve.population"):
        expected = Path(lib).resolve().joinpath(*name.split(".")).with_suffix(".py")
        check(
            Path(sys.modules[name].__file__).resolve() == expected, "unexpected population import"
        )
    state = random.getstate()
    try:
        db = ordered_database(
            ProgramDatabase,
            DatabaseConfig(
                num_islands=2,
                random_seed=seed,
                archive_size=12,
                population_size=32,
                migration_interval=3,
            ),
        )
        by_id = {}
        for index, row in enumerate(rows):
            pid = row["id"]
            by_id[pid] = row["recipe"]
            # Shift to a strictly positive monotone fitness for roulette selection.
            val = gain(plan, 0, row["score"])
            fitness = 0.5 + math.atan(val) / math.pi
            program = Program(
                id=pid,
                code=encode(row["recipe"]),
                language="json",
                parent_id=row.get("parent"),
                generation=index,
                timestamp=index,
                metrics={"combined_score": fitness},
            )
            db.add(program, index, target_island=index % 2)
            db.increment_island_generation()
            if db.should_migrate():
                db.migrate_programs()
            db.next_island()
        # Early singletons can leave an island empty.
        if not db.islands[db.current_island]:
            db.next_island()
        parent, inspirations = db.sample(2)

        def origin(p):
            return next(k for k, recipe in by_id.items() if encode(recipe) == p.code)

        return origin(parent), [origin(p) for p in inspirations]
    finally:
        random.setstate(state)


def view(plan, rows, bank, policy):
    """Utility at the observed horizon, corrected for the common training curve."""
    short = [r for r in rows if r["action"] != "extend"]
    options = {}
    stopped = {key for row in rows for key in row.get("stopped", [])}
    for r in short:
        key = digest(r["recipe"])
        if key in stopped:
            continue
        if key in options:
            continue
        group = [obs for obs in rows if digest(obs["recipe"]) == key]
        trials = [x for x in group if x["action"] != "extend"]
        short_u = statistics.fmean(gain(plan, 0, x["score"]) for x in trials)
        value = forecast(plan, r["recipe"], bank, short_u) if bank else short_u
        extended = [x for x in group if x["action"] == "extend"]
        if extended:
            # On the adaptive design all finalists with a completed extension
            # compete at the same horizon. Never directly rank two different budgets.
            value = statistics.fmean(gain(plan, 0, x["score"]) for x in extended)
        options[key] = {
            "row": r,
            "value": value,
            "short": short_u,
            "replicates": len(trials),
            "extended": len(extended),
        }
    return list(options.values())


def winner(plan, rows, bank, policy):
    items = view(plan, rows, bank, policy)
    mature = [x for x in items if x["extended"]]
    return max(mature or items, key=lambda x: (x["value"], x["short"]))["row"]


def _choices(plan, parent, base, rng, kind, previous, inspirations):
    fields = plan["scope"]["fields"]
    keys = sorted(fields)
    out = []
    seen = {encode(r["recipe"]) for r in previous}
    for attempt in range(160):
        cand = parent.copy()
        if kind == "global" or attempt >= 75:
            cand = {**base, **{k: rng.choice(fields[k]) for k in keys}}
        else:
            for _ in range(1 + int(attempt >= 32)):
                key = rng.choice(keys)
                if inspirations and rng.random() < 0.25:
                    cand[key] = rng.choice(inspirations)[key]
                else:
                    cand[key] = rng.choice(fields[key])
        if encode(cand) not in seen:
            out.append(cand)
            seen.add(encode(cand))
        if len(out) == 8:
            break
    if not out:
        out = [r["recipe"] for r in previous[-8:]]
    rng.shuffle(out)
    return [out[i % len(out)] for i in range(8)]


def prompt(plan, choices, parent, score):
    scope = sorted(plan["scope"]["fields"])

    def fmt(r):
        return ",".join(str(r[k]) for k in scope)

    obj = plan["objective"]
    intro = (
        f"Choose a recipe to {obj['direction']}imize {obj['metric']} for {plan['name']}. "
        f"Fields {','.join(scope)}. Current {fmt(parent)} scored {score:.4f}. "
    )
    return intro + " ".join(f"{c}={fmt(r)}" for c, r in zip("ABCDEFGH", choices)) + ". One letter."


def proposal(plan, base, rows, history, policy, seed, index, lib=None, archive=None):
    check(rows and all(r["split"] == "dev" for r in rows + history), "non-development history")
    bank = history if policy in ("arx", "memory") else []
    ranking = view(plan, rows, bank, policy)
    eligible = sorted(
        [v for v in ranking if not v["extended"]], key=lambda v: v["value"], reverse=True
    )
    stopped = []
    if policy in ("arx", "schedule") and len(eligible) >= 4:
        # Drop an unextended branch only when its utility is separated
        # from the leader by more than the current cross-recipe dispersion.
        spread = statistics.pstdev(x["value"] for x in eligible)
        if eligible[0]["value"] - eligible[-1]["value"] > max(1e-8, 1.5 * spread):
            stopped = [digest(eligible.pop()["row"]["recipe"])]
            ranking = [x for x in ranking if digest(x["row"]["recipe"]) not in stopped]
    top = max(ranking, key=lambda v: v["short"])["row"]
    best = eligible[0]["row"] if eligible else top
    action = "branch"
    inspirations = []
    rng = random.Random(seed_of(seed, "proposal", index))
    if policy == "openevolve":
        parent, others = archive if archive is not None else population(rows, plan, seed, lib)
        chosen = next(r for r in rows if r["id"] == parent)
        inspirations = [r["recipe"] for r in rows if r["id"] in others]
    elif policy == "greedy":
        chosen = top
    elif policy == "tpe":
        chosen, action = top, "explore"
    else:
        chosen = best
        action = "explore" if index % 3 == 0 or len(ranking) < 2 else "branch"
    # Only public, pre-registered development slots are available to this scheduler.
    n = plan["budget"]["search"]
    if policy in ("schedule", "arx") and n >= 5:
        remaining = n - index
        distinct = [x for x in eligible if x["row"]["action"] != "baseline"]
        if remaining <= min(3, n // 3) and eligible:
            action = "extend"
            chosen = best
        elif index >= 2 and distinct and index % 5 == 2:
            # Replicate when the lead is small relative to the dispersion of this bank.
            leaders = eligible[:2]
            spread = statistics.pstdev([x["value"] for x in eligible])
            if len(leaders) > 1 and leaders[0]["value"] - leaders[1]["value"] <= max(
                1e-8, 1.5 * spread
            ):
                choice = next((x for x in distinct if x["replicates"] == 1), None)
                if choice:
                    action, chosen = "replicate", choice["row"]
        elif bank and eligible:
            # Evidence can redirect an otherwise local move towards a fresh region.
            if gain(plan, 0, top["score"]) > gain(plan, 0, best["score"]) and index % 2:
                action = "explore"
    parent = chosen["recipe"]
    kind = "global" if action == "explore" else "local"
    choices = _choices(plan, parent, base, rng, kind, rows, inspirations)
    return {
        "action": action,
        "parent": chosen["id"],
        "inspirations": inspirations,
        "stopped": stopped,
        "choices": choices,
        "prompt": prompt(plan, choices, parent, chosen["score"]),
    }


def _scale(values):
    mean = statistics.fmean(values)
    spread = statistics.pstdev(values)
    return [(x - mean) / spread if spread > 1e-9 else 0.0 for x in values]


def select(plan, base, rows, history, policy, tuned, offer, response):
    choices = offer["choices"]
    action = offer["action"]
    parent = next(r for r in rows if r["id"] == offer["parent"])
    prior = [0.0] * 8
    if policy in ("arx", "memory"):
        prior = [forecast(plan, r, history) for r in choices]
    elif policy == "tpe":
        observed = [(r["recipe"], gain(plan, 0, r["score"])) for r in rows]
        prior = [tpe_score(r, observed, tuned["fraction"], tuned["prior"]) for r in choices]
    scores = [a + 1.5 * b for a, b in zip(_scale(response["logits"]), _scale(prior))]
    index = max(range(8), key=scores.__getitem__)
    recipe = choices[index]
    if "candidate" in response:
        check(response["candidate"].keys() <= plan["scope"]["fields"].keys(), "agent scope")
        offered = {**parent["recipe"], **response["candidate"]}
        enforce(plan, base, offered)
        if action not in ("extend", "replicate"):
            recipe, index = offered, None
    if action in ("extend", "replicate"):
        recipe = parent["recipe"]
    if action not in ("extend", "replicate") and any(
        encode(r["recipe"]) == encode(recipe) for r in rows
    ):
        action = "replicate"
        parent = next(r for r in rows if encode(r["recipe"]) == encode(recipe))
    enforce(plan, base, recipe)
    delta = {k: v for k, v in recipe.items() if parent["recipe"][k] != v}
    rationale = {
        "replicate": "Check whether the short gain survives a different initialization",
        "extend": "Check whether a shortlisted recipe keeps improving for another interval",
        "explore": "Measure an untested combination outside the current branch",
        "branch": "Test a local change to the selected parent",
    }[action]
    if index is None and response.get("hypothesis") and action not in ("extend", "replicate"):
        rationale = response["hypothesis"]
    if delta:
        rationale += " (" + ", ".join(f"{k}={v}" for k, v in sorted(delta.items())) + ")"
    return {
        "action": action,
        "recipe": recipe,
        "parent": parent["id"],
        "hypothesis": rationale,
        "selection_parent": offer["parent"],
        "prompt_sha256": digest(offer["prompt"].encode()),
        "slate": choices,
        "agent": response,
        "preferred": index,
        "prior": prior,
        "inspirations": offer["inspirations"],
        "stopped": offer["stopped"],
        "retrieved": [r["id"] for r in nearest(recipe, history)]
        if policy in ("arx", "memory")
        else [],
    }
