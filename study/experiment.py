"""Run from the repository root. Search has no terminal evaluator or test feedback."""

import argparse
import json
import platform
import resource
import subprocess
import sys
import time
from collections import Counter

import numpy as np

from arx.exchange import digest, plan_of
from study.calibrate import read, train_models, verify_development
from study.neural import dataset, native
from study.policies import controls, forest_bank, measure, prior
from study.records import RUN, bundle, checkpoint, encode, frozen, identity, interruptions, write
from study.sources import PINS, PMLB, ROOT, STUDY, WORK, fetch, sha
from study.workloads import (
    BLOCKS,
    NAS,
    Archive,
    Search,
    architecture,
    confirm,
    divided,
    live_networks,
)

MODELS = STUDY / "models"


def memory():
    n = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return n if sys.platform == "darwin" else n * 1024


def meter(call):
    def children():
        t = resource.getrusage(resource.RUSAGE_CHILDREN)
        return int((t.ru_utime + t.ru_stime) * 1e9)

    before = children()
    w, c = time.perf_counter_ns(), time.process_time_ns()
    result = call()
    return result, {
        "wall_ns": time.perf_counter_ns() - w,
        "cpu_ns": time.process_time_ns() - c,
        "rss_high_water": memory(),
        "subprocess_cpu_ns": children() - before,
    }


def project(stage, *args):
    subprocess.run(["node", "study/lcbench.mjs", stage, WORK, *args], check=True, cwd=ROOT)


def prepare():
    for source in PINS:
        fetch(source)
    project("dev")
    out = WORK / "regenerated"
    train_models(out)
    if identity(out)["models"] != identity(MODELS)["models"]:
        raise ValueError("regenerated forecast weights changed")


def run_policies(profile, service, key, attrs=None, forest=None):
    b = plan_of(prior(profile))
    rows = {}
    for label, policy in controls(profile, attrs, key, forest).items():
        row = measure(policy, b, service)
        if isinstance(service, Archive) and service.times is not None:
            levels = row["ledger"]["levels"]
            row["ledger"]["prepaid"] = [service.times[i][levels[i] - 1] for i in row["selected"]]
            row["ledger"]["logged_search"] = sum(
                service.times[i][t - 1] for i, t in enumerate(levels) if t
            )
        if label != "exchange":
            del row["events"]
        rows[label] = row
    return rows


def archive_run(profile, service, task, attrs=None, forest=None):
    arms = run_policies(profile, service, task, attrs, forest)
    paid = arms["exchange"]["ledger"]["levels"]
    proof = {"quality": [v[:t] for v, t in zip(service.curves, paid)]}
    if attrs is not None:
        proof.update(attributes=attrs, elapsed=[v[:t] for v, t in zip(service.times, paid)])
    return {"profile": profile, "arms": arms, "prefix": proof}


def key(suite, name, i):
    return f"{suite}/{name}/{i:03d}"


def env():
    import joblib
    import scipy
    import sklearn
    import threadpoolctl

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "joblib": joblib.__version__,
        "threadpoolctl": threadpoolctl.__version__,
        "sklearn": sklearn.__version__,
        "system": platform.system(),
        "machine": platform.machine(),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "compiler": subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
    }


def search():
    verify_development(WORK / "dev")
    signature = identity(MODELS)
    if (RUN / "freeze.json").exists():
        print("verified", frozen(RUN, MODELS)[0], flush=True)
        return
    context = digest(signature)
    write(RUN / "start.json", encode({"context": context, "environment": env()}))
    _, decode = meter(lambda: project("search"))
    forest, training = meter(forest_bank)
    _, compile_time = meter(native)
    rows = []

    def record(task, build):
        def timed():
            result, stats = meter(build)
            return {**result, "measured": stats}

        rows.append(
            checkpoint(
                "search", task, context, timed, units=1540 if task.startswith("fresh/") else 0
            )
        )

    for name, ix, data in read("search"):
        if data.shape != (1520, 21, 4):
            raise ValueError("wrong validation projection")
        anchors, pools = divided(name, len(data))
        for i, ids in enumerate(pools):
            task = key("lc", name, i)

            def lc():
                service = Archive(data[ids, :, 0], data[ids, :, 3])
                attrs = [ix["inputs"][j] for j in ids]
                return {
                    **archive_run("counts", service, task, attrs, forest),
                    "ids": [ix["ids"][j] for j in ids],
                }

            record(task, lc)
        print("search", name, len(rows), flush=True)
    for name in NAS:
        data, q, horizon = architecture(name)
        profile = "short" if horizon == 20 else "curves"
        _, pools = divided(name, len(data))
        for i, ids in enumerate(pools):
            task = key("nas", name, i)

            def nas():
                return {
                    **archive_run(profile, Archive(data[ids]), task),
                    "ids": ids,
                    "quantum": q,
                }

            record(task, nas)
        print("search", name, len(rows), flush=True)
    for name in PMLB:
        net = dataset(name, "search")
        for i in range(BLOCKS):
            task = key("fresh", name, i)

            def live():
                worker = Search(net, name, i)
                arms = run_policies("fresh", worker, task)
                return {"arms": arms, "profile": "fresh", "live": worker.report()}

            record(task, live)
        print("search", name, len(rows), flush=True)
    keys = [r["key"] for r in rows]
    counts = Counter(k.split("/")[0] for k in keys)
    if counts["lc"] != 810 or counts["fresh"] != len(PMLB) * BLOCKS or counts["nas"] != 604:
        raise ValueError("incomplete enrollment")
    if identity(MODELS) != signature:
        raise ValueError("inputs changed during search")
    seal = {
        "identity": signature,
        "count": len(rows),
        "counts": dict(counts),
        "environment": env(),
        "overhead": {"projection": decode, "trees": training, "compile": compile_time},
        "keys": digest(keys),
        "search": bundle(RUN, "search", rows),
    }
    write(RUN / "freeze.json", encode(seal))
    print("frozen", frozen(RUN, MODELS)[0], flush=True)


def nominees(case):
    return set().union(*(row["selected"] for row in case["arms"].values()))


def confirm_all():
    # There is one global barrier, including the held-out transfer workloads.
    sealed, cases = frozen(RUN, MODELS)
    if (RUN / "complete.json").exists():
        from study.records import released

        print("verified", len(released(RUN, MODELS)[0]), flush=True)
        return
    header = json.loads((RUN / "freeze.json").read_text())
    if env() != header["environment"]:
        raise ValueError("confirmation runtime differs from the frozen search")
    _, decode = meter(lambda: project("final", header["search"]))
    rows = []

    def save(task, build):
        def checked():
            result, stats = meter(build)
            return {**result, "nominees": sorted(nominees(cases[task])), "measured": stats}

        rows.append(checkpoint("confirm", task, sealed, checked))

    def score_archive(suite, name, data, ids=None):
        anchors, pools = divided(name, len(data))
        # These 80 references are available to the scorer alone.
        target = sorted(data[anchors, 0].tolist())[71]
        for i, pool in enumerate(pools):
            task = key(suite, name, i)
            if cases[task]["ids"] != ([ids[k] for k in pool] if ids is not None else pool):
                raise ValueError("swapped trial ID")

            def evaluate():
                result = {
                    "target": target,
                    "endpoint": data[pool, 0].tolist(),
                    "references": data[anchors, 0].tolist(),
                }
                if suite == "lc":
                    result.update(valid=data[pool, 1].tolist(), seconds=data[pool, 2].tolist())
                return result

            save(task, evaluate)
        print("assessed", name, len(rows), flush=True)

    for name, ix, data in read("final"):
        if data.shape != (1520, 1, 3) or not np.isfinite(data).all():
            raise ValueError(f"bad terminal projection for {name}")
        score_archive("lc", name, data[:, 0, :], ix["ids"])
    for name in NAS:
        data, _, _ = architecture(name, terminal=True)
        score_archive("nas", name, data)
    for name in PMLB:
        nets = live_networks(name)
        for i in range(BLOCKS):
            task = key("fresh", name, i)
            save(task, lambda: confirm(nets, name, i, nominees(cases[task]), sealed=sealed))
        print("confirmed", name, len(rows), flush=True)
    if [r["key"] for r in rows] != list(cases) or frozen(RUN, MODELS)[0] != sealed:
        raise ValueError("freeze changed")
    from study.check import check_all

    check_all(cases, {r["key"]: r["data"] for r in rows})
    end = {
        "interrupted": interruptions(),
        "freeze": sealed,
        "outcomes": bundle(RUN, "outcomes", rows),
        "terminal_projection": decode,
    }
    write(RUN / "complete.json", encode(end))
    print("complete", sha(encode(end)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "search", "confirm", "all"))
    phase = parser.parse_args().phase
    for name, func in (("prepare", prepare), ("search", search), ("confirm", confirm_all)):
        if phase in (name, "all"):
            # One receipt per invocation, including interrupted attempts.
            tick = time.time_ns()
            wall, cpu = time.perf_counter_ns(), time.process_time_ns()
            write(RUN / "costs" / f"{tick}-{name}.start", encode({"phase": name, "started": tick}))
            try:
                _, cost = meter(func)
            except BaseException as err:
                write(
                    RUN / "costs" / f"{tick}-{name}.json",
                    encode(
                        {
                            "phase": name,
                            "error": type(err).__name__,
                            "wall_ns": time.perf_counter_ns() - wall,
                            "cpu_ns": time.process_time_ns() - cpu,
                            "rss_high_water": memory(),
                        }
                    ),
                )
                raise
            write(RUN / "costs" / f"{tick}-{name}.json", encode({"phase": name, **cost}))
            print(name, cost, flush=True)


if __name__ == "__main__":
    main()
