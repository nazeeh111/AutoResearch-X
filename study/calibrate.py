"""Build priors using only development IDs on the eight development tasks."""

import json
import random
import time

import numpy as np

from arx.calibration import History, fit
from arx.exchange import Budget
from study.sources import STUDY, WORK, sha

ARCHIVE = Budget()
CONTEXT = Budget(warm=32, checkpoints=(1, 5, 10, 15, 20), slots=7)
FRESH = Budget(checkpoints=(2, 10, 20, 32), horizon=48, restarts=5)
# Covers the short 20-epoch runs in the architecture archive without interpolation.
SHORT = Budget(checkpoints=(2, 3, 4, 8), horizon=20)
PROFILES = {
    "counts": (CONTEXT, 5, True, 0.0),
    "wide": (ARCHIVE, 5, True, 0.0),
    "best": (CONTEXT, 1, True, 0.0),
    "priced": (CONTEXT, 5, True, 1.0),
    "curves": (ARCHIVE, 5, False, 0.0),
    "short": (SHORT, 5, False, 0.0),
    "fresh": (FRESH, 5, False, 0.0),
}


def verify_development(folder):
    manifest = json.loads((STUDY / "dev.json").read_text())
    if any(sha((folder / name).read_bytes()) != expected for name, expected in manifest.items()):
        raise ValueError("development data differ from the locked projection")


def read(name):
    folder = WORK / name
    if name == "dev":
        verify_development(folder)
    index = json.loads((folder / "index.json").read_text())
    for ds in index["names"]:
        data = np.fromfile(folder / (ds + ".bin"), dtype="<f8")
        yield ds, index, data.reshape(len(index["ids"]), index["epochs"], -1)


def examples(hits, attributes, repeats=3):
    train, audit = [], []
    for name, ix, data in read("dev"):
        if len(ix["ids"]) != 480 or data.shape != (480, 50, 4):
            raise ValueError("incorrect development partition")
        quality = data[:, :, 0].tolist()
        price = data[:, :, 3].tolist()
        for dest, start, end in ((train, 0, 288), (audit, 288, 480)):
            for r in range(repeats):
                order = list(range(start, end))
                random.Random(f"arx/exchange/{name}/{r}").shuffle(order)
                for offset in range(0, len(order), 48):
                    ids = order[offset : offset + 48]
                    top = set(sorted(ids, key=lambda i: -quality[i][-1])[:hits])
                    dest.append(
                        History(
                            tuple(f"{name}/{ix['ids'][i]}" for i in ids),
                            tuple(tuple(quality[i]) for i in ids),
                            tuple(i in top for i in ids),
                            tuple(tuple(ix["inputs"][i]) for i in ids) if attributes else (),
                            tuple(tuple(price[i]) for i in ids),
                        )
                    )
    return train, audit


def train_models(out, profiles=PROFILES):
    out.mkdir(parents=True, exist_ok=True)
    for key in profiles:
        start, cpu = time.perf_counter(), time.process_time()
        budget, target, attrs, price = PROFILES[key]
        train, audit = examples(target, attrs)
        model = fit(budget, train, audit, price=price)
        raw = (json.dumps(model, sort_keys=True, separators=(",", ":")) + "\n").encode()
        (out / (key + ".json")).write_bytes(raw)
        print(
            key,
            len(train),
            len(audit),
            sha(raw)[:12],
            round(time.perf_counter() - start, 3),
            round(time.process_time() - cpu, 3),
            flush=True,
        )


if __name__ == "__main__":
    train_models(WORK / "models")
