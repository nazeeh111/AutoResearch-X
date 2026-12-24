"""Descriptive forecast check on the census. No ranking, threshold or policy fitting on test tasks."""

import argparse
import json
from pathlib import Path
from statistics import fmean

import numpy as np

from study.boundary_data import SERIES
from study.boundary_jobs import K, N, decisions, proxy_signals
from study.boundary_policy import fit, frame
from study.boundary_runs import PUBLIC, chain
from study.check import require


def forecasts(history, screens):
    """Read historical outcomes, paid prefixes and optional validation signs only."""
    model = fit(history)
    bank = [
        (signal, all(outcome))
        for case in history.values()
        for signal, outcome in zip(proxy_signals(case), decisions(case), strict=True)
    ]
    prior = fmean(y for _, y in bank)
    rates = [fmean(y for g, y in bank if g == v) for v in (False, True)]
    output = {}
    for key, case in screens.items():
        values = np.full((N, 2 * (K + 1)), 1e-5)
        values[:, model.classes_] += model.predict_proba(frame(case["screen"], case["recipes"]))
        values /= values.sum(axis=1)[:, None]
        joint = values.reshape(N, 2, K + 1)
        batch = []
        for i, g in enumerate(proxy_signals(case)):
            marginal = float(joint[i, :, K].sum())
            require(marginal == case["plan"]["survival"][i][-1], "historical forecast changed")
            row = joint[i, int(g)]
            updated = float(row[K] / row.sum())
            batch.append(dict(base=prior, sign=rates[int(g)], prefix=marginal, updated=updated))
        output[key] = batch
    return output


def report(stages):
    pred = forecasts(stages["history"], stages["screen"])
    scores = {"tables": [], "series": []}
    for key, p in pred.items():
        group = "series" if key.rsplit("/", 1)[0] in SERIES else "tables"
        for row, y in zip(p, decisions(stages["exam"][key]), strict=True):
            scores[group].append({k: (v - all(y)) ** 2 for k, v in row.items()})
    scores["all"] = scores["tables"] + scores["series"]
    return {
        g: dict(n=len(x), brier={k: fmean(r[k] for r in x) for k in x[0]})
        for g, x in scores.items()
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, default=PUBLIC)
    args = p.parse_args()
    data, _ = chain(args.work)
    print(json.dumps(report(data), sort_keys=True))
