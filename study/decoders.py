"""Apply the registered curve rule to the original two decoders. See decoder.md."""

import argparse
import gzip
import itertools
import platform
import random
import resource
import time
from collections import defaultdict
from importlib.metadata import version
from statistics import fmean

from arx.common import check, decode, digest, number, read, seed_of, source_id
from arx.contract import decision, enforce, snapshot
from arx.exchange import Observation
from arx.ledger import Ledger
from arx.study import exclusive
from arx.worker import Runtime, rss
from scripts.reference_forward import evaluate, source_text
from study.calibrate import FRESH
from study.policies import controls, measure
from study.records import encode, write
from study.sources import ROOT, STUDY, WORK

LOCAL = WORK / "decoders"
PUBLIC = STUDY / "results" / "decoders"
TASKS = ("nanochat", "rtl")
SETTINGS = ("final", "transfer")
HOURS = {"search": 4, "confirm": 12}
ARMS = ("exchange", "fixed-6", "fixed-5", "fixed-4", "fixed-3", "halving", "point-5", "longer-5")


def design(task):
    plan = read(ROOT / "examples" / task / "plan.json")
    repo = snapshot(plan, ROOT)
    fields = plan["scope"]["fields"]
    pool = [dict(zip(fields, row, strict=True)) for row in itertools.product(*fields.values())]
    pool.remove(repo["recipe"])
    recipes = random.Random(seed_of("arx/paired/v2", task)).sample(pool, FRESH.size)
    for recipe in recipes:
        enforce(plan, repo["recipe"], recipe)
    return dict(plan=plan, blob=repo["blob"], recipes=recipes, baseline=repo["recipe"])


def sources():
    files = (
        "study/decoders.py",
        "study/decoder.md",
        "study/records.py",
        "study/calibrate.py",
        "arx/exchange.py",
        "study/models/fresh.json",
        "study/policies.py",
        "scripts/reference_forward.py",
    )
    return {"engine": source_id(), **{p: digest((ROOT / p).read_bytes()) for p in files}}


def seed(task, phase, lane):
    return seed_of("arx/paired/v2", task, phase, lane)


def search(task, fit):
    """Each policy sees a paid slice. Share computation of identical seed prefixes."""
    for lane in range(2):
        a, b = [fit(-1, lane, "dev", 0, 2, None, repeat=j) for j in range(2)]
        check(a["checkpoint"] == b["checkpoint"] and a["curve"] == b["curve"], "baseline drift")
    states, curves, arms = {}, defaultdict(list), {}
    policies = controls("fresh", None, task)
    for name in ARMS:
        longer = name == "longer-5"
        stride = 2 if longer else 1

        def observe(i, t):
            stop = t * stride
            values = []
            for lane in range(2 // stride):
                key = i, lane
                curve = curves[key]
                if len(curve) < stop:
                    result = fit(i, lane, "dev", len(curve), stop, states.get(key))
                    states[key] = result["checkpoint"]
                    curve.extend(score for _, score in result["curve"])
                values.append(curve[stride - 1 : stop : stride])
            return Observation(tuple(-fmean(pair) for pair in zip(*values, strict=True)), t)

        arm = measure(policies["point-5" if longer else name], FRESH, observe)
        cost = arm["ledger"]
        check(2 * cost["search"] + 480 * len(arm["selected"]) + 488 == 3542, "unequal spend")
        arms[name] = arm
    return arms


def confirmations(task, plan, arms, fit):
    ids = sorted({i for arm in arms.values() for i in arm["selected"]})
    rows, outcomes = {}, {}
    for i in [-1, *ids]:
        pairs = {}
        for split in SETTINGS:
            pairs[split] = []
            for lane in range(5):
                row = fit(i, lane, split, 0, FRESH.horizon, None)
                key = (split, lane)
                value = row["reference"]["loss"]
                if i == -1:
                    rows[key] = value
                else:
                    pairs[split].append(dict(seed=row["seed"], baseline=rows[key], candidate=value))
        if i != -1:
            outcomes[str(i)] = decision(plan, pairs)
    return outcomes


def report(arms, outcomes):
    results = {}
    for name, arm in arms.items():
        passing = [i for i in arm["selected"] if outcomes[str(i)]["verdict"] == "promote"]
        first = passing[0] if passing else arm["selected"][0]
        results[name] = {
            "hits": passing,
            "adopt": first if passing else None,
            "quality": outcomes[str(first)]["selected_mean"],
            "target": outcomes[str(first)]["target_met"],
        }
    return results


class Runner:
    """Execute the same job stream for training and for read-only receipt replay."""

    def __init__(self, spec, phase, recorded=None):
        self.spec, self.phase, self.recorded = spec, phase, recorded
        self.rows, self.ledgers, self.offsets = [], {}, defaultdict(int)
        self.spent = 0.0
        self.runtime = Runtime(phase, {}) if recorded is None else None
        self.origin = digest(spec)

    def execute(self, group, job, info, initial):
        ledger = self.ledgers.setdefault(group, None)
        if ledger is None:
            ledger = self.ledgers[group] = Ledger(LOCAL, group, self.origin)
        j = self.offsets[group]
        self.offsets[group] += 1
        if j < len(ledger.rows):
            row = ledger.rows[j]
        else:
            available = HOURS[self.phase] * 3600 - self.spent
            check(available > 0, "decoder worker budget exhausted")
            row = ledger.run(
                info["id"],
                lambda _: (job, info, initial),
                self.runtime,
                available,
                self.case["plan"],
                self.phase,
            )
        check("error" not in row, f"decoder job failed in {group}: {row.get('error_type')}")
        if self.phase == "confirm":
            start = time.monotonic()
            ref = evaluate(
                ledger.blob(row["checkpoint"]),
                self.task,
                row["seed"],
                row["split"],
                row["recipe"]["activation"],
                self.text,
            )
            row = {**row, "reference": {**ref, "wall_s": time.monotonic() - start}}
        return row

    def select(self, task):
        self.task = task
        self.case = self.spec["tasks"][task]
        if self.runtime and self.phase == "confirm":
            self.text = source_text(task, ROOT / "work")

    def __call__(self, i, lane, split, start, stop, initial, repeat=0):
        plan = self.case["plan"]
        q = plan["protocol"]["quantum"] // 8
        recipe = self.case["baseline"] if i == -1 else self.case["recipes"][i]
        job = dict(
            task=plan["evaluator"],
            seed=seed(self.task, self.phase, lane),
            start=q * start,
            end=q * stop,
            horizon=q * 48,
            quantum=q if split == "dev" else 8 * q,
            split=split,
            recipe=recipe,
            **plan["hardware"],
        )
        group = f"{self.task}-{self.phase}-{i}"
        key = f"{group}/{lane}/{split}/{repeat}/{start}-{stop}"
        info = {"trial": i, "id": key, "initial": initial}
        if self.runtime:
            row = self.execute(group, job, info, initial)
        else:
            row = self.recorded[len(self.rows)]
        check(
            all(row[k] == v for k, v in {**job, **info, "phase": self.phase}.items()),
            "job identity mismatch",
        )
        check(
            [t for t, _ in row["curve"]]
            == list(range(job["start"] + job["quantum"], job["end"] + 1, job["quantum"])),
            "missing evaluation",
        )
        check(number(row["score"]) and all(number(s) for _, s in row["curve"]), "nonfinite")
        check(len(row["checkpoint"]) == 64 and "error" not in row, "missing state")
        charge = row["cost"]
        check(
            charge["calls"] == charge["usd"] == 0
            and number(charge["wall_s"], 0, charge["authorized_s"]),
            "invalid worker charge",
        )
        self.spent += charge["wall_s"]
        check(self.spent <= HOURS[self.phase] * 3600, "worker budget overrun")
        if split == "dev":
            check(row["score"] == row["curve"][-1][1] and "reference" not in row, "dev score")
        else:
            ref = row["reference"]
            check(
                abs(row["score"] - ref["loss"]) < 0.00002
                and ref["targets"] == row["details"]["targets"],
                "independent score mismatch",
            )
        self.rows.append(row)
        if self.runtime and len(self.rows) % (25 if split == "dev" else 5) == 0:
            print(self.phase, len(self.rows), key, round(self.spent, 2), flush=True)
        return row


def untimed(arms):
    """Compare decisions and debits exactly across machines, apart from runtime."""
    return {
        n: {**r, "ledger": {k: v for k, v in r["ledger"].items() if not k.endswith("_ns")}}
        for n, r in arms.items()
    }


def exercise(spec, phase, freeze=None, recorded=None):
    runner = Runner(spec, phase, recorded["jobs"] if recorded else None)
    out = {}
    try:
        for task in TASKS:
            runner.select(task)
            if phase == "search":
                out[task] = search(task, runner)
                if recorded:
                    check(
                        digest(untimed(out[task])) == digest(untimed(recorded[task])),
                        "different shortlist",
                    )
            else:
                out[task] = confirmations(task, runner.case["plan"], freeze[task], runner)
                if recorded:
                    check(out[task] == recorded[task], "wrong promotion")
    finally:
        if runner.runtime:
            runner.runtime.close()
    if recorded:
        check(len(runner.rows) == len(recorded["jobs"]), "extra jobs")
    return {**out, "jobs": runner.rows}


def load_stage(root, phase, binding):
    raw = (root / (phase + ".json.gz")).read_bytes()
    obj = decode(gzip.decompress(raw))
    check(obj["spec"] == binding, "decoder source or input changed")
    return obj, digest(raw)


def run(root, phase, verify):
    spec = {"tasks": {t: design(t) for t in TASKS}, "source": sources()}
    freeze = None
    if phase == "confirm":
        freeze, identity = run(root, "search", True)
        spec = {**spec, "search": identity}
    target = root / (phase + ".json.gz")
    if not verify and not target.exists():
        env = {n: version(n) for n in ("torch", "safetensors", "numpy")}
        env.update(
            python=platform.python_version(), machine=platform.machine(), os=platform.system()
        )
        if freeze:
            check(env == freeze["environment"], "training environment changed")
        write(root / (phase + ".start"), encode({"spec": spec, "environment": env}))
        start, cpu = time.perf_counter(), time.process_time()
        result = exercise(spec, phase, freeze)
        costs = resource.getrusage(resource.RUSAGE_CHILDREN)
        meter = dict(
            wall_s=time.perf_counter() - start,
            controller_s=time.process_time() - cpu,
            child_s=costs.ru_utime + costs.ru_stime,
            rss_bytes=rss(),
        )
        write(
            target,
            gzip.compress(encode(dict(spec=spec, **result, environment=env, meter=meter)), mtime=0),
        )
    obj, identity = load_stage(root, phase, spec)
    exercise(spec, phase, freeze, obj)
    print(phase, identity, len(obj["jobs"]), "verified", flush=True)
    if freeze:
        for task in TASKS:
            print(task, report(freeze[task], obj[task]))
    return obj, identity


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("search", "confirm", "check", "freeze"))
    args = parser.parse_args()
    if args.phase in ("check", "freeze"):
        run(PUBLIC, "search" if args.phase == "freeze" else "confirm", True)
    else:
        with exclusive(LOCAL):
            run(LOCAL, args.phase, False)
