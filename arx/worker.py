"""A narrow request/response stream. No pickle, paths, shell, imports or code in jobs."""

from __future__ import annotations

import base64
import contextlib
import os
import random
import re
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .common import check, decode, digest, encode, number, source_id
from .contract import NEURAL, valid_recipe
from .tasks import evaluate

LINE = 12 * 1024 * 1024
QWEN = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"


def pack(blob):
    return base64.b64encode(blob).decode("ascii") if blob is not None else None


def unpack(text):
    return base64.b64decode(text, validate=True) if text is not None else None


@contextlib.contextmanager
def deadline(seconds):
    """SIGALRM interrupts a blocked pipe even during a silent external call."""
    if seconds <= 0:
        raise TimeoutError("time limit")

    def expire(*_):
        raise TimeoutError("time limit")

    old = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def rss():
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if sys.platform == "darwin" else 1024 * value)


def send(obj):
    print(encode(obj), flush=True)


def serve(data, phase):
    identity = source_id()
    while line := sys.stdin.buffer.readline(LINE + 1):
        try:
            check(len(line) <= LINE, "worker request size")
            msg = decode(line)
            job = msg["job"]
            check(msg["source"] == identity, "remote worker version mismatch")
            check(
                job["split"] in (("dev",) if phase == "search" else ("final", "transfer")),
                "worker split boundary",
            )
            check(
                0 <= job["start"] < job["end"] <= job["horizon"] and job["quantum"] > 0,
                "worker step budget",
            )
            valid_recipe(job["task"], job["recipe"])

            def progress(step, state, curve, train, test):
                if step < job["end"]:
                    send(
                        dict(
                            step=step,
                            checkpoint=pack(state),
                            curve=curve,
                            training_s=train,
                            evaluation_s=test,
                            id=msg["id"],
                        )
                    )

            # The process dies on a broken parent pipe. A remote orphan also has
            # a worker-side upper time bound independent of the SSH connection.
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.setitimer(signal.ITIMER_REAL, msg["seconds"])
            try:
                result, state = evaluate(job, data, unpack(msg.get("checkpoint")), progress)
                send({"id": msg["id"], "result": result, "checkpoint": pack(state), "rss": rss()})
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        except Exception as exc:
            send({"error": type(exc).__name__ + " " + str(exc)[:300]})


class Pipe:
    """Single-owner, killable worker, with a private working directory."""

    def __init__(self, argv):
        self.temp = tempfile.TemporaryDirectory(prefix="arx-worker-")
        env = {
            k: os.environ[k]
            for k in (
                "PATH",
                "SYSTEMROOT",
                "LANG",
                "LC_ALL",
                "CUDA_VISIBLE_DEVICES",
                "LD_LIBRARY_PATH",
                "DYLD_LIBRARY_PATH",
                "SSH_AUTH_SOCK",
            )
            if k in os.environ
        }
        env.update(
            HOME=self.temp.name,
            TMPDIR=self.temp.name,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONHASHSEED="0",
            CUBLAS_WORKSPACE_CONFIG=":4096:8",
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            VECLIB_MAXIMUM_THREADS="1",
        )
        self.proc = subprocess.Popen(
            argv,
            cwd=self.temp.name,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def write(self, text):
        check("\n" not in text and len(text) < LINE, "request framing")
        self.proc.stdin.write((text + "\n").encode())
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline(LINE + 1)
        check(0 < len(line) <= LINE and line.endswith(b"\n"), "worker response framing")
        result = decode(line)
        check(isinstance(result, dict), "invalid response")
        if "error" in result:
            raise ValueError(str(result["error"])[:300])
        return result

    def close(self):
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.proc.wait(timeout=5)
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.temp.cleanup()


def runtime_identity(options):
    result = {}
    for key in ("agent", "ranker", "weights", "evaluator"):
        path = options.get(key)
        if path:
            p = Path(path)
            check(p.is_file(), f"missing trusted {key}")
            import hashlib

            with p.open("rb") as f:
                result[key] = hashlib.file_digest(f, "sha256").hexdigest()
    if options.get("weights") or options.get("ranker"):
        check(
            result.get("weights") == QWEN and "ranker" in result and "agent" not in result,
            "supply pinned Qwen3-0.6B and the ranker, or a separate agent",
        )
    if options.get("fresh_worker"):
        result["fresh_worker"] = True
    if options.get("ssh"):
        check(
            re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.@-]{0,100}", options["ssh"])
            and "evaluator" not in result,
            "invalid remote endpoint",
        )
        result["ssh"] = digest(options["ssh"])
    return result


class Runtime:
    def __init__(self, phase, options):
        self.phase, self.options = phase, options
        self.work = self.model = None
        self.source = source_id()

    def close(self):
        for pipe in (self.model, self.work):
            if pipe:
                pipe.close()
        self.model = self.work = None

    def infer(self, offer, seed):
        check(self.phase == "search", "inference after freeze")
        opts = self.options
        if opts.get("ranker"):
            if self.model is None:
                self.model = Pipe([str(Path(opts[k]).resolve()) for k in ("ranker", "weights")])
            self.model.write(offer["prompt"])
            ans = self.model.read()
            check(
                ans.get("tokens") == 384 and number(ans.get("unpadded"), 1, 384),
                "model token count",
            )
        elif opts.get("agent"):
            if self.model is None:
                self.model = Pipe(
                    [sys.executable, "-I", "-u", "-B", str(Path(opts["agent"]).resolve())]
                )
            self.model.write(encode({**offer, "seed": seed}))
            ans = self.model.read()
            check(
                type(ans.get("tokens")) is int and number(ans.get("tokens"), 0, 1000000),
                "reported token count",
            )
            if "candidate" in ans:
                check(
                    set(ans) <= {"candidate", "tokens", "hypothesis"}
                    and isinstance(ans["candidate"], dict)
                    and ans["candidate"].keys() <= offer["space"].keys(),
                    "agent wrote outside the edit scope",
                )
                text = ans.get("hypothesis", "")
                check(
                    isinstance(text, str) and len(text) <= 300 and (not text or text.isprintable()),
                    "unsafe hypothesis",
                )
                return {**ans, "logits": [0.0] * 8}
        else:
            rng = random.Random(seed)
            ans = {"logits": [rng.random() for _ in range(8)], "tokens": 0}
        check(
            set(ans) <= {"logits", "tokens", "unpadded"}
            and isinstance(ans.get("logits"), list)
            and len(ans["logits"]) == 8
            and all(number(x, -1e6, 1e6) for x in ans["logits"]),
            "agent must rank eight proposals",
        )
        return ans

    def execute(self, job, checkpoint, seconds, progress):
        if self.options.get("fresh_worker") and self.work:
            self.work.close()
            self.work = None
        opts = self.options
        if self.work is None:
            if opts.get("evaluator"):
                argv = [sys.executable, "-I", "-B", "-u", str(Path(opts["evaluator"]).resolve())]
            elif opts.get("ssh"):
                argv = [
                    "ssh",
                    "-T",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "StrictHostKeyChecking=yes",
                    "--",
                    opts["ssh"],
                    "arx",
                    "worker",
                    "--phase",
                    self.phase,
                ]
            else:
                # -I keeps the candidate repository and PYTHONPATH off the import path.
                source = str(Path(__file__).resolve().parent.parent)
                snippet = (
                    "import sys; sys.path.insert(0,sys.argv[1]); from arx.worker import serve; "
                    "serve(sys.argv[2],sys.argv[3])"
                )
                argv = [
                    sys.executable,
                    "-I",
                    "-u",
                    "-B",
                    "-c",
                    snippet,
                    source,
                    str(Path(opts.get("data") or "work/data").resolve()),
                    self.phase,
                ]
            self.work = Pipe(argv)
        if opts.get("evaluator"):
            tic = time.monotonic()
            self.work.write(encode(job))
            result = self.work.read()
            score = result.get("score")
            check(set(result) == {"score"} and number(score), "evaluator returns one finite score")
            return (
                {
                    "score": score,
                    "curve": [[job["end"], score]],
                    "training_s": 0,
                    "evaluation_s": time.monotonic() - tic,
                    "details": {},
                },
                None,
                None,
            )
        ident = digest(job)
        self.work.write(
            encode(
                {
                    "job": job,
                    "id": ident,
                    "source": self.source,
                    "checkpoint": pack(checkpoint),
                    "seconds": max(seconds, 0.001),
                }
            )
        )
        while True:
            msg = self.work.read()
            check(msg.get("id") == ident, "wrong job response")
            state = unpack(msg.pop("checkpoint"))
            if "step" in msg:
                check(job["start"] < msg["step"] < job["end"], "invalid partial receipt")
                progress(msg, state)
                continue
            result = msg["result"]
            check(
                number(result["score"])
                and number(result["training_s"], 0)
                and number(result["evaluation_s"], 0)
                and (job["task"] in NEURAL) == bool(state),
                "invalid evaluation receipt",
            )
            return result, state, msg["rss"]
