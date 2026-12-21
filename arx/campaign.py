"""Drive the confirmation scheduler against a reviewed repository and isolated worker."""

import math
import random
import time
from pathlib import Path
from statistics import fmean

from .challenge import audit_weights, missed_fraction
from .common import atomic, check, digest, encode, number, read, seed_of, source_id
from .confirmation import confirmation_queue
from .contract import NEURAL, decision, enforce, gain, patch, target_met, validate
from .exchange import plan_of
from .ledger import Ledger
from .study import assignment, exclusive, paired_rows, setup
from .tickets import default_model, next_action
from .worker import Runtime


def implementation():
    return digest(
        [
            source_id(),
            *[
                digest(Path(__file__).with_name(f).read_bytes())
                for f in (
                    "campaign.py",
                    "tickets.py",
                    "exchange.py",
                    "challenge.py",
                    "confirmation.py",
                )
            ],
        ]
    )


def proposals(plan, base, n, seed, slate):
    fields = plan["scope"]["fields"]
    if slate is None:
        # Index a mixed-radix edit space without materializing its Cartesian product.
        skip = 0
        for k, values in fields.items():
            skip = skip * len(values) + list(map(encode, values)).index(encode(base[k]))
        count = math.prod(map(len, fields.values()))
        check(count > n, "scope needs more distinct edits for this profile")
        slate = []
        for x in random.Random(seed).sample(range(count - 1), n):
            x += int(x >= skip)
            changes = {}
            for k, values in reversed(fields.items()):
                x, j = divmod(x, len(values))
                if encode(values[j]) != encode(base[k]):
                    changes[k] = values[j]
            slate.append({"changes": changes, "hypothesis": "Vary " + ", ".join(sorted(changes))})
    check(isinstance(slate, list) and len(slate) == n, "wrong slate length")
    entries = []
    seen = {digest(base)}
    for row in slate:
        check(isinstance(row, dict) and set(row) == {"changes", "hypothesis"}, "invalid proposal")
        change, why = row["changes"], row["hypothesis"]
        check(isinstance(change, dict) and change.keys() <= fields.keys(), "unknown change")
        check(
            isinstance(why, str) and why.isprintable() and 0 < len(why) <= 2048,
            "invalid hypothesis",
        )
        recipe = {**base, **change}
        enforce(plan, base, recipe)
        key = digest(recipe)
        check(key not in seen, "duplicate proposal or baseline in slate")
        entries.append({"recipe": recipe, "hypothesis": why})
        seen.add(key)
    return entries


def draw(step, seed):
    current = step["selected"]
    p = {i: v for event in step["events"] for i, v in zip(event["ranked"], event["p"], strict=True)}
    order = [current[-1], *sorted(set(p) - set(current))]
    weights = audit_weights(p[order[0]], [p[i] for i in order[1:]])
    u = random.Random(seed_of(seed, "audit")).random()
    j = next(j for j in range(len(weights)) if sum(weights[: j + 1]) > u)
    return {"order": order, "weights": list(weights), "uniform": u, "index": j, "chosen": order[j]}


class Campaign:
    """Reconstruct a completed prefix on every entry. No evaluator on read-only replay."""

    def __init__(self, root, header, options, started=None):
        self.started = started
        self.carried = self.charged = 0.0
        self.diffs = {}
        self.root, self.header, self.options = root, header, options
        self.plan = header["plan"]
        self.budget = self.plan["budget"]
        self.profile = plan_of(header["model"])
        self.seed = header["seed"]
        self.identity = digest(header)
        self.offsets = {}
        self.books = {}
        self.receipts = []
        self.measured_s = 0.0
        self.runtime = None
        self.ctrl = []
        self.units = 0
        self.sealed = (root / "freeze.json").exists()
        self.closed = (root / "verdict.json").exists()
        check(
            self.sealed
            or (
                not self.closed
                and not any(root.glob("traces/confirm-*.json"))
                and not any(root.glob("private/confirm-*"))
            ),
            "missing freeze before terminal work",
        )

    def commit(self, name, value):
        path = self.root / name
        if path.is_file():
            check(digest(read(path)) == digest(value), "changed record " + str(name))
        else:
            check(
                self.options is not None
                and not self.closed
                and not (self.sealed and self.phase == "search"),
                "missing record " + str(name),
            )
            atomic(path, value)
        return digest(value)

    def allowance(self):
        allowance = self.budget["seconds"]
        if self.phase == "search":
            allowance -= self.budget["reserve_seconds"]
        return allowance

    def elapsed(self):
        # Authorizations reconstruct elapsed time through each earlier dispatch.
        # Charge setup, replay, IPC and persistence when continuing a live run.
        active = max(self.measured_s, self.charged)
        if (
            self.started is not None
            and not self.closed
            and not (self.phase == "search" and self.sealed)
        ):
            active = max(active, self.carried + (time.monotonic() - self.started))
        return active

    def remaining(self):
        return self.allowance() - self.elapsed()

    def close_time(self, filename):
        path = self.root / filename
        elapsed = read(path)["wall_s"] if path.is_file() else self.elapsed()
        check(
            number(
                elapsed, self.elapsed() if path.is_file() else self.measured_s, self.allowance()
            ),
            "elapsed time outside authorization, keeping the baseline",
        )
        if path.is_file():
            self.carried = elapsed
        return elapsed

    def perform(self, i, lane, a, t, split="dev", parent=None):
        if i == -1:
            recipe = self.header["base"]["recipe"]
            why = "Reproduce the pinned baseline"
        else:
            entry = self.header["proposals"][i]
            recipe, why = entry["recipe"], entry["hypothesis"]
        seed = seed_of(self.seed, "race", split, lane)
        job = assignment(self.header, recipe, seed, t, split, start=a)
        state = None
        if a:
            if job["task"] in NEURAL:
                state = parent["checkpoint"]
            else:
                job["previous_score"] = parent["score"]
        group = f"{self.phase}-{i}"
        if group not in self.books:
            self.books[group] = Ledger(self.root, group, self.identity)
            self.offsets[group] = 0
        ledger = self.books[group]
        j = self.offsets[group]
        self.offsets[group] += 1
        uid = ("s" if split == "dev" else "f") + f"{len(self.receipts):04d}"
        if i not in self.diffs:
            self.diffs[i] = patch(self.plan, self.header["base"], recipe)
        info = {
            "trial": i,
            "hypothesis": why,
            "patch": self.diffs[i],
            "action": "baseline" if i < 0 else "extend" if a else "explore",
            "role": "baseline" if i < 0 else "candidate",
            "initial": state,
        }
        if parent:
            info["parent"] = parent["id"]
        existing = j < len(ledger.rows)
        if existing:
            r = ledger.rows[j]
        else:
            check(
                self.runtime is not None
                and not self.closed
                and not (self.sealed and self.phase == "search"),
                "missing paid observation",
            )
            check(self.remaining() > 0, "time exhausted, keeping the baseline")
            r = ledger.run(
                uid,
                lambda _: (job, info, state),
                self.runtime,
                self.remaining(),
                self.plan,
                self.phase,
            )
        check("error" not in r, "incomplete evidence, keeping baseline: " + r.get("error_type", ""))
        expected = {**job, **info, "id": uid, "phase": self.phase}
        check(all(r[k] == v for k, v in expected.items()), "changed dispatch")
        check(
            number(r["score"]) and number(r["cost"]["wall_s"], 0, r["cost"]["authorized_s"]),
            "invalid measurement",
        )
        if self.options is None and r["checkpoint"]:
            ledger.blob(r["checkpoint"])
        self.measured_s += r["cost"]["wall_s"]
        self.charged = max(
            self.charged, self.allowance() - r["cost"]["authorized_s"] + r["cost"]["wall_s"]
        )
        if existing:
            self.carried = max(self.carried, self.charged)
        self.units += t - a
        check(self.remaining() >= 0, "time limit exceeded, keeping the baseline")
        self.receipts.append(r)
        return r

    def screen(self):
        for lane in range(2):
            a, b = [self.perform(-1, lane, 0, 2) for _ in range(2)]
            check(
                math.isclose(a["score"], b["score"], abs_tol=1e-6, rel_tol=1e-6),
                "baseline not reproducible",
            )
        history, heads, times = [], {}, {}
        while True:
            w = time.monotonic()
            act = next_action(
                history,
                model=self.header["model"],
                direction=self.plan["objective"]["direction"],
                attributes=self.header["attributes"],
            )
            elapsed = time.monotonic() - w
            path = self.root / "policy" / f"{len(history)}.json"
            timing = read(path) if path.exists() else {"action": digest(act), "wall_s": elapsed}
            check(
                timing["action"] == digest(act) and number(timing["wall_s"], 0),
                "changed policy response",
            )
            self.commit(path.relative_to(self.root), timing)
            self.ctrl.append(timing)
            self.measured_s += timing["wall_s"]
            check(self.remaining() >= 0, "no time left for search")
            if act["action"] == "freeze":
                break
            rows = []
            for order in act["requests"]:
                i, a, t = order["trial"], order["start"], order["until"]
                observations = []
                for lane in range(2):
                    curve = []
                    last = a
                    stops = [t] if self.plan["evaluator"] in NEURAL else range(a + 1, t + 1)
                    for end in stops:
                        r = self.perform(i, lane, last, end, parent=heads.get((i, lane)))
                        heads[i, lane] = r
                        times[i] = times.get(i, 0) + r["cost"]["wall_s"]
                        curve.extend(x[1] for x in r["curve"])
                        last = end
                    check(
                        len(curve) == t - a and curve[-1] == r["score"], "missing paid measurement"
                    )
                    observations.append(curve)
                rows.append(
                    {
                        "trial": i,
                        "values": [fmean(x) for x in zip(*observations, strict=True)],
                        "cost": times[i],
                    }
                )
            history.append({"ticket": act["ticket"], "results": rows})
        check(self.units == 2 * act["events"][-1]["paid"] + 8, "unbalanced search")
        selected = act["selected"].copy()
        audit = draw(act, self.seed) if self.header["audit"] else None
        if audit:
            selected[-1] = audit["chosen"]
        priority = selected.copy()
        if self.header["reclaim"]:
            for event in reversed(act["events"]):
                priority.extend(i for i in event["ranked"] if i not in priority)
        return {
            "priority": priority,
            "history": history,
            "action": act,
            "selected": selected,
            "audit": audit,
            "source": self.identity,
            "policy": self.ctrl,
            "search": digest(self.receipts),
            "wall_s": self.close_time("freeze.json"),
        }

    def confirm(self, freeze):
        nominees = freeze["selected"]
        settings = ("final", "transfer")
        k = self.profile.restarts
        order = freeze["priority"]
        slots = len(nominees)
        # Every baseline starts from zero. Only a necessary condition of the
        # sealed promotion rule may release the rest of a candidate's tests.
        baseline = [
            self.perform(-1, j // 2, 0, self.profile.horizon, settings[j % 2]) for j in range(2 * k)
        ]
        results = {}
        failures = {}
        margin = self.plan["objective"]["margin"]

        def compare(i, j):
            row = self.perform(i, j // 2, 0, self.profile.horizon, settings[j % 2])
            base = baseline[j]
            results.setdefault(i, []).extend((base, row))
            delta = gain(self.plan, base["score"], row["score"])
            if delta <= margin:
                failures.setdefault(
                    i, dict(split=row["split"], seed=row["seed"], gain=delta, receipt=row["id"])
                )
                return False
            return True

        path = confirmation_queue(
            order, slots, range(2 * k), compare, minimum=1 if self.header["reclaim"] else 2 * k
        )
        means = [fmean(a["score"] for a in baseline if a["split"] == s) for s in settings]
        outcomes = {}
        for i, raw in results.items():
            if len(raw) == 4 * k:
                result = decision(self.plan, paired_rows(raw))
            else:
                check(i in failures, "insufficient evidence to stop")
                result = {
                    "verdict": "retain",
                    "failure": failures[i],
                    "pairs": len(raw) // 2,
                    "selected_mean": fmean(means),
                    "target_met": all(target_met(self.plan, v) for v in means),
                }
            outcomes[str(i)] = result
        passed = [i for i in path["started"] if outcomes[str(i)]["verdict"] == "promote"]
        check(passed == path["survivors"], "inconsistent decision rule")
        check(
            self.units
            == 2 * (self.profile.total + self.profile.restarts * self.profile.horizon) + 8,
            "unbalanced confirmation",
        )
        audit = freeze["audit"]
        estimate = (
            missed_fraction(audit["weights"], audit["index"], audit["chosen"] in passed)
            if audit
            else None
        )
        self.reconcile()
        head = digest(self.receipts)
        elapsed = self.close_time("verdict.json")
        report = {
            "freeze": digest(freeze),
            "outcomes": outcomes,
            "queue": {key: path[key] for key in ("seal", "started", "diagnostics")},
            "comparisons": len(path["jobs"]),
            "promoted": passed,
            "verdict": "promote" if passed else "retain",
            "selected": passed[0] if passed else -1,
            "audit_estimate": estimate,
            "head": head,
            "units": self.units,
            "wall_s": elapsed,
            "worker_and_policy_s": self.measured_s,
            "policy_s": math.fsum(row["wall_s"] for row in self.ctrl),
            "usd": elapsed * self.budget["hourly_usd"] / 3600 + self.header["proposal_usd"],
        }
        check(report["usd"] <= self.budget["max_usd"], "price ceiling")
        check(
            {f"trial-{i}.patch" for i in passed}.issuperset(
                p.name for p in (self.root / "patches").glob("*.patch")
            ),
            "unexpected patch",
        )
        self.commit("verdict.json", report)
        for i in passed:
            name = self.root / "patches" / f"trial-{i}.patch"
            body = patch(
                self.plan, self.header["base"], self.header["proposals"][i]["recipe"]
            ).encode()
            if name.exists():
                check(name.read_bytes() == body, "changed confirmed patch")
            else:
                check(self.options is not None, "missing confirmed patch")
                atomic(name, body)
        return report

    def reconcile(self):
        check(all(len(b.rows) == self.offsets[k] for k, b in self.books.items()), "unpaid receipt")
        found = set(
            p.stem
            for p in (self.root / "traces").glob("*.json")
            if self.phase == "confirm" or p.name.startswith("search-")
        )
        check(found == set(self.books), "unexpected ledger")

    def run(self, freeze_only=False):
        for phase in ("search", "confirm"):
            self.phase = phase
            self.runtime = Runtime(phase, self.options) if self.options is not None else None
            try:
                if phase == "search":
                    freeze = self.screen()
                    self.reconcile()
                    self.commit("freeze.json", freeze)
                    if freeze_only:
                        return {
                            "verdict": "frozen",
                            "selected": freeze["selected"],
                            "freeze": digest(freeze),
                        }
                    self.identity = digest(freeze)
                else:
                    result = self.confirm(freeze)
            finally:
                if self.runtime:
                    self.runtime.close()
        return result


def validate_header(header):
    check(header["engine"] == implementation(), "changed execution code")
    check(header["schema"] == "exchange-2" and type(header["reclaim"]) is bool, "unknown assessor")
    plan = header["plan"]
    base = header["base"]["recipe"]
    validate(plan, base)
    check(header["base"]["sha256"] == digest(header["base"]["raw"].encode()), "changed scope blob")
    b = plan_of(header["model"])
    p = plan["protocol"]
    check(
        p["long"] == b.horizon and p["seeds"] == b.restarts,
        f"the model needs long={b.horizon}, seeds={b.restarts}",
    )
    check(p["history"] == 0, "use history=0 and supply a fitted model for historical evidence")
    limit = 2 * (b.total - b.reserve(len(b.checkpoints) - 1)) + 8
    check(plan["budget"]["search"] >= limit, f"allow at least {limit} search units for this model")
    check(len(header["proposals"]) == b.size, "wrong proposal count")
    for entry in header["proposals"]:
        enforce(plan, base, entry["recipe"])
    check(
        len({digest(entry["recipe"]) for entry in header["proposals"]} | {digest(base)})
        == b.size + 1,
        "duplicate proposal",
    )
    if header["audit"]:
        check(b.size > b.slots, "no rejects to audit")
    seeds = [
        seed_of(header["seed"], "race", split, i)
        for split in ("dev", "final", "transfer")
        for i in range(2 if split == "dev" else b.restarts)
    ]
    check(len(set(seeds)) == len(seeds), "seed collision, change the study seed")


def run_exchange(
    plan,
    repository,
    out,
    *,
    revision="HEAD",
    seed=17,
    options=None,
    model=None,
    slate=None,
    attributes=None,
    audit=False,
    reclaim=False,
    freeze_only=False,
):
    """Run or resume a repository campaign. The editable inputs are typed scalar changes."""
    started = time.monotonic()
    root = Path(out)
    options = options or {}
    check(
        options.keys() <= {"data", "ssh", "evaluator", "fresh_worker"},
        "supply an agent's screened edits as a proposal slate",
    )
    with exclusive(root):
        path = root / "exchange.json"
        if not path.exists():
            check(not any(p.name != ".lock" for p in root.iterdir()), "choose an empty run folder")
        previous = read(path) if path.is_file() else None
        if previous and revision == "HEAD":
            revision = previous["base"]["commit"]
        header = setup(plan, repository, revision, options, seed, ["arx"], 1)
        model = default_model() if model is None else model
        b = plan_of(model)
        check(b.size <= plan["budget"]["search"], "insufficient proposal budget")
        edits = proposals(plan, header["base"]["recipe"], b.size, seed, slate)
        header.update(
            schema="exchange-2",
            reclaim=reclaim,
            policies=["exchange"],
            engine=implementation(),
            model=model,
            attributes=attributes,
            proposals=edits,
            audit=audit,
            proposal_usd=0 if slate is None else plan["budget"]["proposal_usd"] * b.size,
            supplied=slate is not None,
        )
        validate_header(header)
        if previous is None:
            atomic(path, header)
        else:
            check(digest(header) == digest(previous), "run inputs changed")
        return Campaign(root, header, options, started).run(freeze_only)


def replay_exchange(root):
    """Recompute every allocation and paired verdict with the original receipts only."""
    root = Path(root)
    header = read(root / "exchange.json")
    validate_header(header)
    return Campaign(root, header, None).run(freeze_only=not (root / "verdict.json").exists())
