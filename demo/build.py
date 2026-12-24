"""Compile a standalone evidence viewer from the sealed, publicly releasable records."""

import json

from arx.exchange import digest, race
from study.check import assess, profile, require
from study.neural import BASE
from study.records import released
from study.sources import ROOT, STUDY, sha

HERE = ROOT / "demo"


def present(key, case, out, *, census, design):
    """All four branches were purchased under matching fixed-depth controls."""
    model = profile("fresh")
    arms = case["arms"]
    live = case["live"]

    def recall(i, old, t):
        from arx import Observation

        return Observation(tuple(live["quality"][i][:t]), t)

    path = race(model, recall, freeze_at=3)
    require(digest(path) == arms["fixed-3"]["trace"], "unverified alternate path")
    stages = []
    for e in path["events"][1:]:
        control = arms[f"fixed-{e['slots']}"]
        r = e["slots"]
        require(control["selected"] == e["ranked"][:r], "alternative nomination mismatch")
        stages.append(
            {
                "at": e["at"],
                "slots": r,
                "paid": e["paid"],
                "reserve": e["reserve"],
                "order": e["ranked"],
                "turnover": e["turnover"],
                "reversals": e["reversals"],
                "score": [round(v, 4) for v in e["p"]],
                "options": e["options"],
            }
        )
    covered = set(i for s in stages for i in s["order"][: s["slots"]])
    require(covered.issubset({int(i) for i in out["fits"]}), "incomplete funding")
    runs = {**census["fits"], **out["fits"]}
    hits = assess(case, census)
    require(set(runs) == {str(i) for i in range(-1, 48)}, "incomplete census")
    require(assess(case, out) == hits.intersection(out["nominees"]), "rerun changed promotion")
    return {
        "key": key,
        "stages": stages,
        "opening": path["events"][0]["ranked"],
        "auto": arms["exchange"]["stage"],
        "trace": arms["exchange"]["trace"],
        "loss": [[round(-q, 6) for q in seq] for seq in live["quality"]],
        "params": [[float(format(x, ".7g")) for x in r] for r in live["recipes"]],
        "base": BASE,
        "accepted": sorted(hits),
        "missedByAll": sorted(hits - set(out["nominees"])),
        "challenge": design,
        "funded": out["nominees"],
        "tests": {i: [-r["reference"] for r in rows] for i, rows in runs.items()},
        "seeds": [r["seed"] for r in out["fits"]["-1"]],
        "testRows": out["test_rows"],
        "states": {i: [r["state"] for r in rows] for i, rows in runs.items()},
        "validation": live["validation_rows"],
        "seconds": {
            i: sum(r["fit_and_score_ns"] + r["reference_ns"] for r in rows) / 1e9
            for i, rows in runs.items()
        },
    }


def render(examples, panels, path, *, sealed=None, queue=None):
    def picks(c):
        winners = set(c["accepted"])
        return [len(set(s["order"][: s["slots"]]) & winners) for s in c["stages"]]

    def example(direction):
        for i, c in enumerate(examples):
            counts = picks(c)
            if (counts[2] - counts[1]) * direction > 0:
                return i
        return None

    stats = {
        k: {field: group[field] for field in ("means", "comparisons", "depths", "dominates")}
        for k, group in panels.items()
    }
    payload = {
        "cases": examples,
        "study": stats,
        "backups": queue,
        "freeze": sealed,
        "recover": example(1),
        "harm": example(-1),
    }
    page = (
        (HERE / "template.html").read_text().replace("/*CSS*/", (HERE / "replay.css").read_text())
    )
    page = page.replace("/*CODE*/", (HERE / "replay.js").read_text())
    page = page.replace(
        "/*DATA*/",
        json.dumps(payload, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c"),
    )
    if queue is None:
        page = page.replace('<button data-act="backups">Backups</button>', "")
    page = page.replace('},{"key":', '},\n{"key":')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page)
    return sha(path.read_bytes())


def backup_case(key, case, first, long):
    """Expose only the paired scores, precommitted orders and verified outcomes."""
    groups = {}
    for name, arm in case["arms"].items():
        selected = arm["selected"]
        order = arm["order"]
        modes = {}
        for mode in ("complete", "reclaim"):
            initial = first["policies"][name][mode]
            result = long["strategies"][name][mode]
            require(
                len(initial["used"]) == 10 * len(selected) and len(result["tested"]) == 6,
                "unmatched queue",
            )
            require(initial["started"] == order[: len(initial["started"])], "wrong backup order")
            modes[mode] = {
                "approved": result["confirmed"],
                "count": len(initial["started"]),
                "leftover": initial["diagnostics"],
            }
        groups[name] = {"order": order, "slots": len(selected), **modes}
    return {
        "key": key,
        "arms": groups,
        "seeds": case["seeds"] + case["extra"],
        "stage": first["passed"],
        "both": long["replicated"],
        "scores": {
            str(i): [-first["fits"][f"{i}/{j}"]["reference"] for j in range(10)]
            + [-v["reference"] for v in long["fits"][str(i)]]
            for i in range(-1, 48)
        },
    }


def backups():
    from study.refill_runs import PUBLIC, readback, report

    seal, stages, phases = readback(PUBLIC, "long")
    table = report(stages, phases)
    require(table == json.loads((PUBLIC / "results.json").read_bytes()), "changed backup study")
    rows = [
        backup_case(k, v, stages["confirm"][k], stages["long"][k])
        for k, v in stages["search"].items()
    ]
    return {"records": rows, "contrast": table["primary"], "seal": seal}


def main():
    from study.census import verified
    from study.statistics import summarize

    _, designs, census = verified(STUDY / "results")
    cases, results = released()
    shown = [
        present(k, c, results[k], census=census[k], design=designs[k])
        for k, c in cases.items()
        if k.startswith("fresh/")
    ]
    require(len(shown) == 100, "missing campaign")
    stats = summarize(cases, results)
    print(
        render(
            shown,
            stats,
            HERE / "index.html",
            queue=backups(),
            sealed=sha((STUDY / "results/freeze.json").read_bytes()),
        )
    )


if __name__ == "__main__":
    main()
