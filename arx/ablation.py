"""Reconsider one move at a time on an observed control path, without new training."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .audit import verify_freeze
from .common import check, digest, read, seed_of
from .ledger import Ledger
from .policy import proposal, select, winner
from .study import campaign_names, prior_rows

ALTERNATIVES = {"schedule": "arx", "fixed": "memory"}


def decision(row):
    return {"action": row["action"], "parent": row["parent"], "recipe": digest(row["recipe"])}


def switch(header, prefix, bank, policy, seed, index, row):
    """Use exactly the same history through the step before the observed action."""
    plan, base = header["plan"], header["base"]["recipe"]
    alternative = ALTERNATIVES[policy]
    original = proposal(plan, base, prefix, [], policy, seed, index)
    other = proposal(plan, base, prefix, bank, alternative, seed, index)
    check(
        original["choices"] == row["slate"] and original["stopped"] == row["stopped"],
        "control path drift",
    )
    same_input = original["prompt"] == other["prompt"] and original["choices"] == other["choices"]
    observed = decision(row)
    changed = None
    response = row["agent"]
    if other["action"] in ("extend", "replicate"):
        # For these two requests, select ignores the slate and uses the parent's recipe.
        parent = next(r for r in prefix if r["id"] == other["parent"])
        changed = {
            "action": other["action"],
            "parent": parent["id"],
            "recipe": digest(parent["recipe"]),
        }
        evidence = "forced"
    elif not response.get("skipped") and (same_input or "ranker" not in header["runtime"]):
        # The built-in seeded ranker is a function only of the seed and step.
        changed = decision(select(plan, base, prefix, bank, alternative, None, other, response))
        evidence = "same_input" if same_input else "same_seed"
    else:
        evidence = "unobserved_ranking"

    def describe(x):
        return {k: x[k] for k in ("action", "parent", "stopped")}

    return {
        "trial": row["id"],
        "control": describe(original),
        "retrieval": describe(other),
        "observed": observed,
        "alternate": changed,
        "ranking": evidence,
        "prompt_changed": not same_input,
        "action_changed": original["action"] != other["action"],
        "parent_changed": original["parent"] != other["parent"],
        "stop_changed": original["stopped"] != other["stopped"],
        "move_changed": changed != observed if changed is not None else None,
    }


def counts(rows):
    known_changes = sum(r["move_changed"] is True for r in rows)
    missing = sum(r["move_changed"] is None for r in rows)
    return {
        "positions": len(rows),
        "planned_action_changes": sum(r["action_changed"] for r in rows),
        "planned_parent_changes": sum(r["parent_changed"] for r in rows),
        "changed_stops": sum(r["stop_changed"] for r in rows),
        "changed_inputs": sum(r["prompt_changed"] for r in rows),
        "identified_moves": len(rows) - missing,
        "changed_moves_bounds": [known_changes, known_changes + missing],
        "support": dict(Counter(r["ranking"] for r in rows)),
    }


def ablate(study, *, details=False):
    """A frozen development-only diagnostic. Report unidentified edits explicitly."""
    root = Path(study)
    header = read(root / "study.json")
    seal = read(root / "freeze.json")
    verify_freeze(root, header, seal)
    check("agent" not in header["runtime"], "custom agent behavior cannot be inferred offline")
    check(not read(root / "calibration.json").get("failure"), "calibration failed")
    bank = prior_rows(Ledger(root, "history", digest(header)))
    check(bank, "a prior bank is required")
    result = {}
    for policy, alternate in ALTERNATIVES.items():
        if policy not in header["policies"]:
            continue
        slots, nominations, failed = [], {}, []
        for name, block, mode in campaign_names(header):
            if mode != policy:
                continue
            lock = seal["campaigns"][name]
            if not lock["candidate"]:
                failed.append(name)
                continue
            rows = Ledger(root, name, digest(header)).rows[: lock["count"]]
            seed = seed_of(header["seed"], "search", block)
            for i, row in enumerate(rows[2:]):
                result_row = switch(header, rows[: i + 2], bank, policy, seed, i, row)
                slots.append({"campaign": name, **result_row})
            # Keep earlier stop decisions exactly as they were on this path.
            changed = winner(header["plan"], rows, bank, alternate)
            nominations[name] = {
                "observed": lock["candidate"],
                "reranked": changed["id"],
                "different_recipe": digest(lock["recipe"]) != digest(changed["recipe"]),
            }
        result[policy] = {
            "with_retrieval": alternate,
            "failed_searches": failed,
            "totals": counts(slots),
            "by_control_action": {
                action: counts([r for r in slots if r["observed"]["action"] == action])
                for action in ("explore", "branch", "extend", "replicate")
            },
            "reranked_only": nominations,
            **({"slots": slots} if details else {}),
        }
    check(result, "include the schedule or fixed control")
    return {
        "freeze": digest(seal),
        "scope": "One move at a time. No estimate of later quality or unobserved model responses.",
        "controls": result,
    }
