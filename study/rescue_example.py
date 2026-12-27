"""Refit the illustrated MUX6 recovery from a clean start and save the states locally."""

import io

import numpy as np

from arx.common import digest
from study.check import require
from study.neural import BASE
from study.records import write
from study.rescue_study import HORIZON, identity, inputs, settings
from study.rescue_trace import ROOT, record, replay
from study.sources import ROOT as REPO
from study.sources import fetch, git, path

KEY, TRIAL = "mux6/7", 5


def refit(folder):
    summary = replay(KEY)
    recipe = summary["recipes"][TRIAL]
    require(TRIAL in summary["decision"]["trial_ids"], "not funded or not qualified")
    screen, seal = record("screen", KEY, ROOT)
    exam, receipt = record("exam", KEY, ROOT)
    require(
        digest(identity()) == seal["context"]
        and digest({"source": identity(), "freeze": digest(seal)}) == receipt["context"],
        "source drift",
    )
    recipes, seeds = settings(KEY)
    require(recipes == summary["recipes"] and seeds == screen["seeds"], "changed intervention")
    upstream = fetch("penn")
    if not (upstream / path("mux6")).exists():
        git("penn", "checkout", "-q", "HEAD", "--", path("mux6"))
    sizes, nets = inputs("mux6", True)
    require(sizes == exam["sizes"], "split drift")
    for j, seed in enumerate(seeds[2:]):
        net = nets[j % 2]
        values = []
        for i, cfg in ((-1, BASE), (TRIAL, recipe)):
            measured, state = net.confirm(cfg, seed)
            r = exam["exam"][i][j]
            require(
                all(r[f] == measured[f] for f in ("seed", "score", "reference", "state")),
                "trained state or score differs",
            )
            # Store only in the ignored work folder. Never load a pickle.
            buf = io.BytesIO()
            np.save(buf, state, allow_pickle=False)
            dest = folder / (r["state"] + ".npy")
            write(dest, buf.getvalue())
            restored = np.load(dest, allow_pickle=False)
            require(
                digest(restored.tobytes()) == r["state"]
                and net.evaluate(cfg, restored) == r["reference"],
                "saved model failed scoring",
            )
            values.append(-r["reference"])
        base, trial = values
        require(trial < 0.99 * base, "long check failed")
        print(
            f"{seed:10d}  reference {base:.6f}   trial {trial:.6f}   gain {1 - trial / base:.2%}",
            flush=True,
        )
    print(f"Verified 12 saved states at {HORIZON} units in {folder.relative_to(REPO)}")


if __name__ == "__main__":
    refit(REPO / "work/v3/mux6")
