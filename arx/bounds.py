"""Tighten logical bounds on a frozen move without estimating new model logits."""

from __future__ import annotations

from pathlib import Path

from .ablation import ablate
from .common import check, digest, encode, read, seed_of
from .ledger import Ledger
from .policy import proposal
from .study import prior_rows


def possible_moves(prefix, offer):
    """Allow every slate index, even ones the actual ranker might never select."""
    prior = {}
    for r in prefix:
        prior.setdefault(encode(r["recipe"]), r["id"])
    candidates = []
    for choice in offer["choices"]:
        # A new selection of a visited recipe is a replication from its first
        # appearance. A planned parent change alone cannot prove a move change.
        origin = prior.get(encode(choice))
        candidates.append(
            {
                "action": "replicate" if origin is not None else offer["action"],
                "parent": origin if origin is not None else offer["parent"],
                "recipe": digest(choice),
            }
        )
    check(candidates and offer["action"] in ("branch", "explore"), "expected an unforced slate")
    return candidates


def identify(observed, candidates):
    """True means a change is forced. None means both outcomes are possible."""
    check(candidates, "empty slate")
    different = {v != observed for v in candidates}
    return different.pop() if len(different) == 1 else None


def summarize(slots):
    changed = sum(s["different"] is True for s in slots)
    unknown = sum(s["different"] is None for s in slots)
    return {
        "positions": len(slots),
        "observed_or_reconstructible": sum(s["ranking"] != "unobserved_ranking" for s in slots),
        "additional_proven_changes": sum(
            s["ranking"] == "unobserved_ranking" and s["different"] is True for s in slots
        ),
        "changed_moves_bounds": [changed, changed + unknown],
        "changed_stops": sum(s["stop_changed"] for s in slots),
    }


def refine_moves(study, *, details=False):
    """Revisit the historical lower bound with all possible ranking indices."""
    folder = Path(study)
    paths = ablate(folder, details=True)
    header = read(folder / "study.json")
    origin = digest(header)
    bank = prior_rows(Ledger(folder, "history", origin))
    controls = {}
    for name, group in paths["controls"].items():
        rows = []
        ledgers = {}
        for position in group["slots"]:
            campaign = position["campaign"]
            different = position["move_changed"]
            alternatives = None
            if different is None:
                check(position["ranking"] == "unobserved_ranking", "unexpected move")
                if campaign not in ledgers:
                    ledgers[campaign] = Ledger(folder, campaign, origin).rows
                index = int(position["trial"][1:])
                block = int(campaign.split("-")[0][1:])
                seed = seed_of(header["seed"], "search", block)
                prefix = ledgers[campaign][:index]
                check(len(prefix) == index and index >= 2, "missing prefix")
                offer = proposal(
                    header["plan"],
                    header["base"]["recipe"],
                    prefix,
                    bank,
                    group["with_retrieval"],
                    seed,
                    index - 2,
                )
                check(
                    all(offer[k] == v for k, v in position["retrieval"].items()),
                    "planned action differs",
                )
                alternatives = possible_moves(prefix, offer)
                different = identify(position["observed"], alternatives)
            rows.append(
                {
                    "campaign": campaign,
                    "trial": position["trial"],
                    "action": position["observed"]["action"],
                    "different": different,
                    "stop_changed": position["stop_changed"],
                    "ranking": position["ranking"],
                    "possible_moves": alternatives,
                }
            )
        controls[name] = {
            "totals": summarize(rows),
            "by_control_action": {
                a: summarize([r for r in rows if r["action"] == a])
                for a in group["by_control_action"]
            },
            **({"slots": rows} if details else {}),
        }
    return {"freeze": paths["freeze"], "historical_choices": digest(paths), "controls": controls}
