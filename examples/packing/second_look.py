"""Run the new controller against the existing operator-owned bin packing evaluator."""

import argparse
import random
from pathlib import Path

from arx import next_action
from arx.common import atomic, check, digest, read, seed_of
from arx.contract import enforce, patch, snapshot
from arx.study import exclusive
from arx.tickets import default_model
from examples.packing.evaluate import measure

HERE = Path(__file__).resolve().parent


def proposals(plan, base):
    rng = random.Random(17)
    fields = plan["scope"]["fields"]
    rows = []
    while len(rows) < 48:
        candidate = {k: rng.choice(v) for k, v in fields.items()}
        enforce(plan, base, candidate)
        if candidate != base and candidate not in rows:
            rows.append(candidate)
    return rows


def experiment(out):
    plan = read(HERE / "plan.json")
    original = snapshot(plan, HERE.parents[1])
    base = original["recipe"]
    slate = proposals(plan, base)
    manifest = {
        "input": original["blob"],
        "proposals": slate,
        "model": digest(default_model()),
        "evaluator": digest((HERE / "evaluate.py").read_bytes()),
        "margin": plan["objective"]["margin"],
    }

    def commit(name, data):
        dest = out / name
        if dest.exists():
            check(digest(read(dest)) == digest(data), "changed receipt " + name)
        else:
            atomic(dest, data)
        return digest(data)

    identity = commit("slate.json", manifest)

    def evaluate(recipe, split, seed, first, until, previous=0):
        return measure(
            {
                "recipe": recipe,
                "start": first,
                "end": until,
                "previous_score": previous,
                "split": split,
                "seed": seed,
            }
        )

    def purchase(name, make):
        dest = out / name
        if not dest.exists():
            payload = make()
            atomic(dest, {"payload": payload, "hash": digest([identity, name, payload])})
        record = read(dest)
        check(record["hash"] == digest([identity, name, record["payload"]]), "altered receipt")
        return record["payload"]

    search_seed = seed_of(identity, "screen")
    scores = purchase(
        "baseline.json", lambda: [evaluate(base, "dev", search_seed, 0, 2) for _ in range(2)]
    )
    check(scores[0] == scores[1], "baseline failed reproduction")
    history = []
    previous = {}
    while True:
        action = next_action(history, direction="min")
        if action["action"] == "freeze":
            break

        def acquire():
            rows = []
            for job in action["requests"]:
                i = job["trial"]
                score = previous.get(i, 0)
                values = []
                for t in range(job["start"], job["until"]):
                    score = evaluate(slate[i], "dev", search_seed, t, t + 1, score)
                    values.append(score)
                rows.append({"trial": i, "values": values})
            return {"ticket": action["ticket"], "results": rows}

        receipt = purchase("round-" + action["ticket"] + ".json", acquire)
        history.append(receipt)
        for row in receipt["results"]:
            previous[row["trial"]] = row["values"][-1]

    # The immutable candidate set and its history exist before the first final stream.
    seal = commit("freeze.json", {"slate": identity, "action": action})
    candidates = action["selected"]
    finals = []
    for j in range(5):
        split = "final" if j < 3 else "transfer"
        seed = seed_of(identity, "confirm", j)

        def confirm():
            return [
                evaluate(p, split, seed, 0, 48) for p in [base, *[slate[i] for i in candidates]]
            ]

        finals.append(purchase(f"{seal}-{split}-{j}.json", confirm))
    passed = [
        i
        for col, i in enumerate(candidates, 1)
        if all(r[0] - r[col] > manifest["margin"] for r in finals)
    ]
    report = {
        "seal": seal,
        "nominees": candidates,
        "passed": passed,
        "excess_bins": finals,
        "search": action["events"][-1]["paid"],
        "confirmation": action["reserve"],
        "baseline": 244,
    }
    commit("verdict.json", report)
    if passed:
        path = out / "confirmed.patch"
        body = patch(plan, original, slate[passed[0]]).encode()
        if path.exists():
            check(path.read_bytes() == body, "changed patch")
        else:
            atomic(path, body)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/second-look"))
    root = parser.parse_args().out
    with exclusive(root):
        result = experiment(root)
    print("Online bin packing · generated streams")
    print(
        result["search"], "search +", result["confirmation"], "confirmation + 244 baseline streams"
    )
    print(
        len(result["passed"]),
        "of",
        len(result["nominees"]),
        "policies beat first fit on all five pairs",
    )
    print(root / "confirmed.patch" if result["passed"] else "Baseline retained")
