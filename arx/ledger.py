"""Single-writer campaign logs, durable intents and content-addressed checkpoints."""

from __future__ import annotations

import math
import time
from pathlib import Path

from .common import atomic, check, digest, number, read
from .worker import deadline


def chain(origin, rows):
    head = origin
    for row in rows:
        head = digest([head, row])
    return head


class Ledger:
    def __init__(self, root, name, origin):
        self.name = name
        self.origin = digest([name, origin])
        self.path = Path(root) / "traces" / (name + ".json")
        self.folder = Path(root) / "private" / name
        self.pending = self.folder / "pending.json"
        self.rows = []
        self.head = self.origin
        if self.path.is_file():
            log = read(self.path)
            self.rows = log["rows"]
            self.head = chain(self.origin, self.rows)
            check(self.head == log["head"], "changed campaign ledger " + name)
            check(len({r["id"] for r in self.rows}) == len(self.rows), "duplicate job")

    @property
    def spent(self):
        return sum(r["cost"]["wall_s"] for r in self.rows)

    @property
    def failed(self):
        return bool(self.rows and "error" in self.rows[-1])

    def store(self, content):
        if content is None:
            return None
        key = digest(content)
        path = self.folder / (key + ".safetensors")
        if path.exists():
            check(digest(path.read_bytes()) == key, "changed saved tensor")
        else:
            atomic(path, content)
        return key

    def blob(self, key):
        if not key:
            return None
        check(
            isinstance(key, str) and len(key) == 64 and all(k in "0123456789abcdef" for k in key),
            "bad checkpoint digest",
        )
        raw = (self.folder / (key + ".safetensors")).read_bytes()
        check(digest(raw) == key, "checkpoint mismatch")
        return raw

    def save_intent(self, state):
        atomic(self.pending, {"state": state, "hash": digest(state)})

    def recover(self, name):
        if not self.pending.is_file():
            return None
        obj = read(self.pending)
        state = obj["state"]
        check(obj["hash"] == digest(state), "damaged intent")
        # If a crash followed ledger commit, the signed-over content already won.
        if self.rows and state["id"] == self.rows[-1]["id"]:
            check(
                state["stage"] == "done"
                and state["result"] == self.rows[-1]
                and chain(self.origin, self.rows[:-1]) == state["parent"],
                "stale effect",
            )
            return None
        check(state["id"] == name and state["parent"] == self.head, "unreconciled job")
        return state

    def commit(self, state):
        row = state["result"]
        check(row["id"] == state["id"] and state["parent"] == self.head, "wrong receipt")
        head = digest([self.head, row])
        atomic(self.path, {"head": head, "rows": self.rows + [row]})
        self.head = head
        self.rows.append(row)
        return row

    def run(self, name, build, runtime, budget_s, plan, phase):
        """Persist a ticket, freeze a proposal, dispatch, then atomically accept the effect."""
        previous = self.recover(name)
        if previous and previous["stage"] == "done":
            return self.commit(previous)
        carry = 0.0
        if previous:
            # Charge all unobserved elapsed time since the durable dispatch,
            # capped by the original authorization. Never re-send a model call.
            carry = min(
                max(0, budget_s), previous["elapsed"] + max(0, time.time() - previous["stamp"])
            )
        begin = time.monotonic()

        def elapsed():
            return carry + (time.monotonic() - begin)

        state = previous or {
            "id": name,
            "parent": self.head,
            "stage": "preparing",
            "attempts": 0,
            "memory_s": 0.0,
            "inference_s": 0.0,
            "stamp": time.time(),
            "elapsed": 0.0,
            "calls": 0,
        }
        state["attempts"] += 1

        def persist():
            state.update(elapsed=elapsed(), stamp=time.time())
            self.save_intent(state)

        def infer(offer, seed):
            state.update(stage="proposing", calls=1)
            persist()
            tic = time.monotonic()
            try:
                return runtime.infer(offer, seed)
            finally:
                state["inference_s"] = time.monotonic() - tic

        def progress(packet, raw):
            prior = initial or {}
            state["partial"] = {
                "step": packet["step"],
                "checkpoint": self.store(raw),
                "curve": prior.get("curve", []) + packet["curve"],
                "training_s": prior.get("training_s", 0) + packet["training_s"],
                "evaluation_s": prior.get("evaluation_s", 0) + packet["evaluation_s"],
            }
            persist()

        info, outcome = {}, {}
        try:
            with deadline(budget_s - elapsed()):
                if previous is not None:
                    check(state["stage"] != "proposing", "unresolved inference, no resubmission")
                if "job" not in state:
                    persist()
                    tic = time.monotonic()
                    job, info, initial_key = build(infer)
                    state.update(
                        memory_s=max(0.0, time.monotonic() - tic - state["inference_s"]),
                        job=job,
                        info=info,
                        stage="running",
                        initial_key=initial_key,
                    )
                    persist()
                job = state["job"].copy()
                info = state["info"]
                initial = state.get("partial")
                if initial:
                    job["start"] = initial["step"]
                previous_key = initial["checkpoint"] if initial else state["initial_key"]
                data = self.blob(previous_key)
                outcome, raw, rss = runtime.execute(job, data, budget_s - elapsed(), progress)
                if initial:
                    outcome["curve"] = initial["curve"] + outcome["curve"]
                    for key in ("training_s", "evaluation_s"):
                        outcome[key] += initial[key]
                outcome.update(checkpoint=self.store(raw), peak_rss_bytes=rss)
                check(number(outcome["score"]), "nonfinite metric")
                if (
                    name == "s001"
                    and self.rows
                    and not math.isclose(
                        outcome["score"], self.rows[0]["score"], abs_tol=1e-6, rel_tol=1e-6
                    )
                ):
                    outcome.update(
                        error="baseline was not reproducible", error_type="BaselineMismatch"
                    )
                check(elapsed() <= budget_s, "response arrived after limit")
        except KeyboardInterrupt:
            # Finish an active model request only if its receipt was already saved.
            runtime.close()
            raise
        except Exception as exc:
            runtime.close()
            outcome = {
                "error": str(exc)[:320] or type(exc).__name__,
                "error_type": type(exc).__name__,
            }
            info = state.get("info", {})
        wall = elapsed()
        if wall > budget_s and "error" not in outcome:
            outcome.update(error="receipt crossed deadline", error_type="TimeoutError")
        cost = {
            "wall_s": wall,
            "authorized_s": max(0, budget_s),
            "overrun_s": max(0, wall - max(0, budget_s)),
            "inference_s": state["inference_s"],
            "memory_s": state["memory_s"],
            "calls": state["calls"],
            "attempts": state["attempts"],
        }
        for key in ("training_s", "evaluation_s"):
            cost[key] = outcome.pop(key, state.get("partial", {}).get(key, 0.0))
        cost["overhead_s"] = max(
            0.0,
            wall - sum(cost[k] for k in ("training_s", "evaluation_s", "inference_s", "memory_s")),
        )
        b = plan["budget"]
        cost["usd"] = wall * b["hourly_usd"] / 3600 + cost["calls"] * b["proposal_usd"]
        result = {
            "id": name,
            "phase": phase,
            **state.get("job", {}),
            **info,
            **outcome,
            "cost": cost,
        }
        state.update(stage="done", result=result)
        persist()
        return self.commit(state)
