"""Chained historical training, freeze, and independent assessment for the boundary test."""

import argparse
import gzip
import json
import time
from pathlib import Path

from arx.common import digest
from arx.study import exclusive
from study.boundary_data import BANK, TASKS, inputs
from study.boundary_jobs import PANEL, SCREEN, decisions, generate, proxy_signals, validate
from study.boundary_policy import RULES, evaluate, fit, freeze
from study.check import require
from study.experiment import env, meter
from study.records import bundle, encode, load, write
from study.refill_runs import attempts, check_time, recovered_cost
from study.sources import ROOT, STUDY, WORK, sha

LOCAL = WORK / "boundary"
PUBLIC = STUDY / "results" / "boundary"
PHASES = ("history", "screen", "exam")
CHARGE = {"history": PANEL + SCREEN, "screen": SCREEN, "exam": PANEL}
KEYS = {
    "history": [f"{n}/{i}" for n in BANK for i in range(2)],
    **{phase: [f"{n}/{i}" for n in TASKS for i in range(6)] for phase in ("screen", "exam")},
}
FILES = (
    "arx/common.py",
    "arx/exchange.py",
    "arx/challenge.py",
    "arx/deferred.py",
    "arx/proxy.py",
    "study/boundary.md",
    "study/boundary.json",
    "study/boundary_jobs.py",
    "study/boundary_data.py",
    "study/boundary_policy.py",
    "study/boundary_runs.py",
    "study/boundary_report.py",
    "study/misses.py",
    "arx/study.py",
    "requirements-exchange.txt",
    "study/pmlb.json",
    "study/tasks.json",
    "study/sources.py",
    "study/check.py",
    "study/neural.py",
    "study/experiment.py",
    "study/mlp.cpp",
    "study/records.py",
    "study/refill_runs.py",
    "study/statistics.py",
)


def binding():
    return {n: sha((ROOT / n).read_bytes()) for n in FILES}


def assess(search, exam):
    require(
        search["parts"] == exam["parts"][:2]
        and search["recipes"] == exam["recipes"]
        and search["seeds"] == exam["seeds"],
        "unpaired development and terminal runs",
    )
    plan = search["plan"]
    signals, truth = proxy_signals(search), decisions(exam)
    return {m: evaluate(plan, signals, truth, m) for m in RULES}


def charge(rows, journal, phase, anchor):
    price = CHARGE[phase]
    for token, obj in journal.items():
        require(
            token.isdigit()
            and obj["key"] in KEYS[phase]
            and obj == dict(key=obj["key"], units=price, phase=phase, context=anchor),
            "unknown charge",
        )
    used = set()
    for key, r in rows.items():
        token = r["attempt"]
        require(token not in used and journal[token]["key"] == key, "unaccounted attempt")
        used.add(token)
    extras = sorted(set(journal) - used)
    return dict(
        completed_units=price * len(rows),
        retry_units=price * len(extras),
        charged_units=price * len(journal),
        interrupted=extras,
    )


def check_row(key, phase, r, previous, model):
    validate(key, r, phase)
    check_time(r["meter"])
    if phase == "screen":
        check_time(r["planning"])
        require(freeze(key, r, model) == r["plan"], "recomputed policy differs")
    if phase == "exam":
        check_time(r["assessment"])
        require(
            digest(assess(previous[key], r)) == digest(r["receipts"]), "campaign replay differs"
        )


def read_phase(root, phase, anchor, prior, expected=None):
    raw = (root / (phase + ".json")).read_bytes()
    m = json.loads(raw)
    require(
        m.pop("checksum") == digest(m) and m["context"] == anchor and m["phase"] == phase,
        "changed seal",
    )
    require(
        m["sources"] == binding() and (expected is None or m["environment"] == expected),
        "source or host changed",
    )
    rows = dict(load(root, phase, m["archive"], anchor))
    require(list(rows) == KEYS[phase], "incomplete coverage")
    require(charge(rows, m["intents"], phase, anchor) == m["bill"], "unreconciled charges")
    if (root / "attempts").exists():
        require(attempts(root, phase) == m["intents"], "changed dispatch log")
    for label in ("phase_cost", "setup", "learning"):
        check_time(m[label])
    model = fit(prior) if phase == "screen" else None
    for key, row in rows.items():
        check_row(key, phase, row, prior, model)
    return sha(raw), rows, m


def run_phase(root, phase, anchor, prior, expected):
    """A durable intent precedes each slate. A lost attempt pays the whole slate."""
    invocation = str(time.time_ns())

    def work():
        environment = env()
        require(expected is None or environment == expected, "training software changed")
        _, setup = meter(lambda: inputs(phase == "history"))
        model, learning = meter(lambda: fit(prior) if phase == "screen" else None)
        batch = []
        rows = {}
        for key in KEYS[phase]:
            prefix = root / "parts" / phase / (key + ".json.gz")
            if prefix.is_file():
                saved = json.loads(gzip.decompress(prefix.read_bytes()))
                row = saved["data"]
                require(
                    saved["key"] == key
                    and saved["context"] == anchor
                    and saved["sha"] == digest(row),
                    "changed interrupted row",
                )
                check_row(key, phase, row, prior, model)
                require(row["attempt"] in attempts(root, phase), "missing charge")
            else:
                token = str(time.time_ns())
                intent = dict(key=key, units=CHARGE[phase], phase=phase, context=anchor)
                write(root / "attempts" / phase / (token + ".start"), encode(intent))

                def execute(key=key, token=token):
                    sample = generate(key, phase)
                    validate(key, sample, phase)
                    if phase == "screen":
                        sample["plan"], sample["planning"] = meter(
                            lambda: freeze(key, sample, model)
                        )
                    if phase == "exam":
                        sample["receipts"], sample["assessment"] = meter(
                            lambda: assess(prior[key], sample)
                        )
                    return dict(sample, attempt=token, invocation=invocation)

                row, cost = meter(execute)
                row["meter"] = cost
                saved = dict(data=row, key=key, context=anchor, sha=digest(row))
                write(prefix, gzip.compress(encode(saved), mtime=0))
            rows[key] = row
            batch.append(saved)
            print(phase, len(rows), "/", len(KEYS[phase]), key, flush=True)
        journal = attempts(root, phase)
        return dict(
            context=anchor,
            phase=phase,
            sources=binding(),
            environment=environment,
            setup=setup,
            invocation=invocation,
            learning=learning,
            intents=journal,
            bill=charge(rows, journal, phase, anchor),
            archive=bundle(root, phase, batch),
        )

    m, cost = meter(work)
    m["phase_cost"] = cost
    m["checksum"] = digest(m)
    write(root / (phase + ".json"), encode(m))


def chain(root, until="exam", *, train=False):
    anchor = digest(binding())
    expected = prior = None
    stages = {}
    costs = {}
    for phase in PHASES:
        if train and not (root / (phase + ".json")).exists():
            run_phase(root, phase, anchor, prior, expected)
        anchor, prior, m = read_phase(root, phase, anchor, prior, expected)
        expected = m["environment"]
        stages[phase] = prior
        costs[phase] = {
            "bill": m["bill"],
            "meter": recovered_cost(m, prior),
            "learning": m["learning"],
            "setup": m["setup"],
        }
        print("verified", phase, anchor, m["bill"], flush=True)
        if phase == until:
            break
    return stages, costs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=(*PHASES, "verify", "compare"))
    p.add_argument("--work", type=Path, default=LOCAL)
    args = p.parse_args()
    if args.phase in PHASES:
        with exclusive(args.work):
            stages, costs = chain(args.work, args.phase, train=True)
            if args.phase != "exam":
                return
            from study.boundary_report import report

            results = report(stages, costs)
            write(args.work / "results.json", encode(results))
    else:
        from study.boundary_report import report

        stages, costs = chain(PUBLIC)
        results = report(stages, costs)
        require(
            (PUBLIC / "results.json").read_bytes() == encode(results), "published statistics differ"
        )
        if args.phase == "compare":
            from study.repeat import scientific

            require(
                (args.work / "screen.json").read_bytes() != (PUBLIC / "screen.json").read_bytes(),
                "same timed screen",
            )

            def observations(r):
                return scientific(
                    {k: v for k, v in r.items() if k not in ("planning", "assessment")}
                )

            other, _ = chain(args.work)
            for k in PHASES:
                for key, v in stages[k].items():
                    require(
                        digest(observations(other[k][key])) == digest(observations(v)),
                        f"first mismatch {k}/{key}",
                    )
            print("repeated campaigns and states match")
    print("primary contrasts", results["primary"])


if __name__ == "__main__":
    main()
