"""Build the offline decision viewer from published records, without network requests."""

import argparse
import json
from pathlib import Path

from arx.common import digest, read
from study.records import load

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "study/results/rescue"


def records():
    report = read(ROOT / "analysis.json")

    def phase(name):
        meta = read(ROOT / (name + ".json"))
        if name == "exam" and digest(meta) != report["exam"]:
            raise ValueError("assessment seal changed")
        return dict(load(ROOT, name, meta["archive"], meta["context"]))

    screens, exams = phase("screen"), phase("exam")
    stats = report["report"]
    cases = {}
    for key, trace in stats["traces"].items():
        r = screens[key]
        curves = r["screen"]["curves"]
        early = sorted(range(24), key=lambda i: (-curves[i][-1], i))
        rows = exams[key]["exam"]
        losses = [[-x["reference"] for x in row] for row in rows]
        late = sorted(range(24), key=lambda i: (sum(losses[i]), i))
        wins = [[x < 0.99 * y for x, y in zip(v, losses[-1], strict=True)] for v in losses[:-1]]
        tested = [[] for _ in curves]
        for i, j, passed in trace["jobs"]:
            if wins[i][j] != passed:
                raise ValueError("changed confirmation")
            tested[i].append(j)
        qualified = [i for i, row in enumerate(tested) if len(row) == 6 and all(wins[i])]
        if qualified != sorted(trace["trial_ids"]) or len(curves) != 24 or len(rows) != 25:
            raise ValueError("decision mismatch")
        cases[key] = dict(
            early=early,
            late=late,
            losses=losses,
            signals=wins,
            curves=[[-x for x in c] for c in curves],
            paid=tested,
            ranks=r["plan"]["orders"]["history"],
            seeds=r["seeds"][2:],
            sample=trace["sampled_ids"],
            hits=trace["trial_ids"],
            used=trace["used"],
            states=[[x["state"] for x in row] for row in rows],
        )
    if len(cases) != 136 or sum(len(x["hits"]) for x in cases.values()) < 1:
        raise ValueError("incomplete demonstration")
    return dict(
        cases=cases, stats={k: stats[k] for k in ("counts", "primary", "overall", "comparisons")}
    )


def build():
    text = (HERE / "audit.html").read_text()
    for key, body in {
        "STYLE": (HERE / "audit.css").read_text(),
        "ENGINE": (HERE / "audit.js").read_text(),
        "DATA": json.dumps(
            records(), allow_nan=False, sort_keys=True, separators=(",", ":")
        ).replace("<", "\\u003c"),
    }.items():
        tag = "/*" + key + "*/"
        if text.count(tag) != 1:
            raise ValueError("unknown placeholder")
        text = text.replace(tag, body)
    return text.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    target = HERE / "rescue.html"
    output = build()
    if cli.parse_args().check:
        if target.read_bytes() != output:
            raise ValueError("rebuild demo/rescue.html")
    else:
        target.write_bytes(output)
    print(target.name, len(output), digest(output))
