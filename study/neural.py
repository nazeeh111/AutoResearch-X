"""Fresh CPU measurements, with one reference NumPy pass per terminal checkpoint."""

import ctypes as ct
import random
import subprocess
import time
from functools import lru_cache

import numpy as np

from study.sources import STUDY, WORK, penn, sha

BASE = (0.03, 0.9, 0.0001, 0.0, 0.0, 0.0)
HORIZON = 48
FLAGS = ["-O3", "-std=c++17", "-ffp-contract=off", "-fPIC", "-shared"]


def seed(*key):
    return int(sha("/".join(map(str, ("exchange/v1", *key))).encode())[:8], 16)


def proposals(dataset, block):
    """Latin hypercube, in order: rate, momentum, L2, dropout, leak, warmup."""
    rng = random.Random(seed("roster", dataset, block))
    values = []
    for _ in range(6):
        values.append([(i + rng.random()) / 48 for i in rng.sample(range(48), 48)])
    return tuple(
        (10 ** (-2.5 + 1.8 * a), 0.95 * b, 10 ** (-5 + 3.5 * c), 0.4 * d, 0.1 * (e > 0.5), 0.3 * f)
        for a, b, c, d, e, f in zip(*values, strict=True)
    )


@lru_cache(maxsize=1)
def native():
    WORK.mkdir(exist_ok=True, parents=True)
    src = STUDY / "mlp.cpp"
    lib = WORK / ("mlp-" + sha(src.read_bytes())[:12] + ".so")
    # Avoid loading a pre-existing library from a downloaded run.
    subprocess.run(["c++", *FLAGS, "-Wall", "-Wextra", str(src), "-o", str(lib)], check=True)
    fun = ct.CDLL(str(lib)).train
    f = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    labels = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
    i = ct.c_int
    fun.argtypes = [i, i, f, ct.c_uint32, f, labels, i, f, i, i, i, f, labels, i, ct.c_bool, f]
    fun.restype = i
    return fun


def prepare(data, setting):
    """A fixed validation subset keeps early queries cheap. Final scoring uses all test rows."""
    x, y, part = data
    if setting not in ("search", "same", "more"):
        raise ValueError("unknown training setting")
    train = np.where(part <= (setting == "more"))[0]
    test = np.where(part == (1 if setting == "search" else 2))[0]
    if setting == "search" and len(test) > 256:
        test = np.array(random.Random(105).sample(test.tolist(), 256))
    if not len(train) or not len(test) or np.intersect1d(train, test).size:
        raise ValueError("invalid evaluation partition")
    mean, scale = x[train].mean(axis=0), x[train].std(axis=0)
    z = np.clip((x - mean) / np.where(scale > 1e-10, scale, 1), -6, 6)
    return Network(z[train], y[train], z[test], y[test])


def dataset(name, setting):
    return prepare(penn(name, final=setting != "search"), setting)


class Network:
    def __init__(self, x, y, v, w):
        self.x, self.y = np.ascontiguousarray(x, dtype="<f8"), np.ascontiguousarray(y, dtype="<i4")
        self.v, self.w = np.ascontiguousarray(v, dtype="<f8"), np.ascontiguousarray(w, dtype="<i4")
        self.dim, self.k = self.x.shape[1], int(self.y.max()) + 1
        for a, b in ((self.x, self.y), (self.v, self.w)):
            if (
                a.shape != (len(b), self.dim)
                or b.shape != (len(a),)
                or not 0 < len(b) < 100000
                or not 0 < self.dim <= 1024
                or not 2 <= self.k <= 32
                or b.min() < 0
                or b.max() >= self.k
                or not np.isfinite(a).all()
            ):
                raise ValueError("invalid training arrays")
        self.count = (self.dim + 1) * 16 + 17 * self.k
        self.train = native()

    def initial(self):
        return np.zeros(2 * self.count, dtype="<f8")

    def advance(self, recipe, random_seed, state, start, end, *, final=False):
        config = np.ascontiguousarray(recipe, dtype="<f8")
        if (
            state.shape != (2 * self.count,)
            or not state.flags.writeable
            or config.shape != (6,)
            or not np.isfinite(config).all()
            or min(config) < 0
            or max(config) >= 1
            or not 0 <= start < end <= HORIZON
        ):
            raise ValueError("bad checkpoint or recipe")
        scores = np.empty((1 if final else end - start) + 2, dtype="<f8")
        code = self.train(
            self.dim,
            self.k,
            config,
            random_seed,
            self.x,
            self.y,
            len(self.y),
            state,
            start,
            end,
            HORIZON,
            self.v,
            self.w,
            len(self.w),
            final,
            scores,
        )
        if code:
            raise RuntimeError(f"trainer returned {code}")
        self.fit_ns, self.eval_ns = map(int, scores[-2:])
        return scores[:-2].tolist()

    def evaluate(self, recipe, state):
        """Independent final forward pass from the trained arrays."""
        first = (self.dim + 1) * 16
        w1 = state[:first].reshape(self.dim + 1, 16)
        w2 = state[first : self.count].reshape(17, self.k)
        z = self.v @ w1[:-1] + w1[-1]
        logits = np.maximum(z, recipe[4] * z) @ w2[:-1] + w2[-1]
        loss = np.logaddexp.reduce(logits, axis=1) - logits[np.arange(len(self.w)), self.w]
        return -float(loss.mean())

    def confirm(self, recipe, random_seed):
        wall, cpu = time.perf_counter_ns(), time.process_time_ns()
        state = self.initial()
        (value,) = self.advance(recipe, random_seed, state, 0, HORIZON, final=True)
        middle, used = time.perf_counter_ns(), time.process_time_ns()
        independent = self.evaluate(recipe, state)
        if not abs(value - independent) < 1e-9:
            raise ValueError("terminal checkpoint failed independent scoring")
        record = {
            "seed": random_seed,
            "score": value,
            "reference": independent,
            "state": sha(state.tobytes()),
            "training_ns": self.fit_ns,
            "evaluation_ns": self.eval_ns,
            "fit_and_score_ns": middle - wall,
            "cpu_ns": used - cpu,
            "reference_ns": time.perf_counter_ns() - middle,
            "reference_cpu_ns": time.process_time_ns() - used,
        }
        return record, state
