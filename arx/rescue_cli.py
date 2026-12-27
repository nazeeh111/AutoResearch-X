"""A resumable audit for a trusted operator with an external paired evaluator."""

import json
import secrets
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from .common import _unique, atomic, check, decode, digest, encode, number
from .funded import UniformAudit, _dispatch, _first
from .rescue import RescueDesign, _assess
from .sequential import SequentialAudit
from .study import exclusive
from .upstream import rejects


def read(path):
    """Only admit JSON numbers that preserve their decimal value in the journal."""

    def decimal(text):
        value = float(text)
        try:
            stable = Decimal(text) == Decimal(str(value))
        except InvalidOperation:
            stable = False
        check(stable, "unsupported decimal precision, use exact scaled integer scores")
        return value

    record = json.loads(path.read_bytes(), parse_float=decimal, object_pairs_hook=_unique)
    encode(record)  # Reject NaN and infinities even outside a score field.
    return record


def commands(root):
    cli = root.add_parser("rescue", help="audit discarded trials under a fixed miss-risk limit")
    actions = cli.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan", help="quote a budget or freeze and draw once")
    plan.add_argument("source", type=Path, help="results.tsv or a prioritized JSON list of IDs")
    plan.add_argument(
        "--misses", type=int, required=True, help="group size to protect against missing"
    )
    plan.add_argument(
        "--risk", default="0.05", help="maximum probability of missing the whole group"
    )
    costs = plan.add_mutually_exclusive_group()
    costs.add_argument("--slots", type=int, help="reserve this many fixed, whole batteries")
    costs.add_argument(
        "--budget", type=int, help="cap on individual checks, defaults to the minimum"
    )
    plan.add_argument("--checks", type=int, help="required checks per trial for a sequential quote")
    plan.add_argument("--rule", type=Path, help="fixed paired test specification for a live audit")
    plan.add_argument("--out", type=Path, help="new audit directory, omit for a quote")
    plan.add_argument(
        "--uniform", action="store_true", help="shuffle all trials without favoring any rank"
    )
    mode = plan.add_mutually_exclusive_group()
    mode.add_argument(
        "--stop-on-first",
        action="store_true",
        help="end a sequential audit at the first fully qualified trial",
    )
    mode.add_argument(
        "--prioritize-funded",
        action="store_true",
        help="visit the highest ranked fully reserved trial first, preserving the audit",
    )
    status = actions.add_parser("status", help="replay and show the next ticket or final bound")
    status.add_argument("folder", type=Path)
    status.add_argument("--expect", help="compare against a privately retained journal head")
    record = actions.add_parser("record", help="commit one evaluator response and advance")
    record.add_argument("folder", type=Path)
    record.add_argument("response", type=Path, help="JSON with ticket, baseline and candidate")


def labels(ids):
    check(
        isinstance(ids, list)
        and ids
        and all(isinstance(s, str) and s and s == s.strip() and s.isprintable() for s in ids)
        and len(ids) == len(set(ids)),
        "need a nonempty list of distinct printable IDs",
    )


def validate(rule):
    check(
        isinstance(rule, dict) and rule.keys() == {"test", "direction", "relative", "checks"},
        "rule must specify test, direction, relative and checks",
    )
    labels([rule["test"]])
    labels(rule["checks"])
    check(
        rule["direction"] in ("min", "max") and number(rule["relative"], lo=0),
        "choose min or max and a nonnegative relative margin",
    )


def lottery(plan, below):
    d = plan["design"]
    ids = plan["ids"]
    labels(ids)
    validate(plan["rule"])
    method = SequentialAudit
    if "uniform" in plan:
        check(
            plan["uniform"] is True and "budget" in d and "dispatch" not in plan,
            "unexpected uniform order",
        )
        method = UniformAudit
    if "budget" in d:
        design = method(len(ids), len(plan["rule"]["checks"]), d["misses"], d["budget"], d["risk"])
        check(design.describe() == d, "inconsistent risk calculation")
        return design, list(design._draw(below))
    design = RescueDesign(len(ids), d["slots"], d["misses"], d["risk"])
    check(design.describe() == d, "inconsistent risk calculation")
    return design, design.draw(below)


def start(args):
    raw = args.source.read_bytes()
    ids = rejects(raw) if args.source.suffix.lower() == ".tsv" else decode(raw)
    labels(ids)
    n = len(ids)
    try:
        risk = Fraction(args.risk)
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError("expected a probability such as 0.05") from error
    check((args.rule is None) == (args.out is None), "supply both --rule and --out to start")
    k = args.checks
    if args.rule is not None:
        check(k is None, "a live audit takes checks from the rule")
        rule = read(args.rule)
        validate(rule)
        k = len(rule["checks"])
    if args.uniform:
        check(
            k is not None and args.slots is None and not args.prioritize_funded,
            "uniform order needs a sequential audit without priority dispatch",
        )
    if k is not None and args.slots is None:
        method = UniformAudit if args.uniform else SequentialAudit
        design = method(n, k, args.misses, args.budget, risk)
    else:
        check(args.budget is None, "--budget requires --checks or a rule")
        check(args.checks is None, "use --budget with --checks")
        t = args.slots if args.slots is not None else RescueDesign(n, n, args.misses, risk).minimum
        design = RescueDesign(n, t, args.misses, risk)
    quote = dict(design=design.describe(), source_sha256=digest(raw))
    if args.uniform:
        quote["uniform"] = True
    if args.stop_on_first:
        check(isinstance(design, SequentialAudit), "stopping at one needs a sequential audit")
        quote["stop_on_first"] = True
    if args.prioritize_funded:
        check(isinstance(design, SequentialAudit), "priority dispatch needs a sequential audit")
        quote["dispatch"] = "priority"
    if args.out is None:
        return {**quote, "state": "quote"}
    args.out.mkdir(parents=True, exist_ok=False)
    tape = []

    def draw(n):
        tape.append(secrets.randbelow(n))
        return tape[-1]

    plan = dict(**quote, ids=ids, rule=rule, nonce=secrets.token_hex(16))
    _, sample = lottery(plan, draw)
    plan.update(tape=tape, sample=sample)
    journal = dict(plan=plan, receipts=[], head=digest(plan))
    report = replay(journal)
    atomic(args.out / "audit.json", journal)
    return report


class _Pause(Exception):
    """A missing or failed measurement must never count as a loss."""


def replay(journal, new=None):
    plan, receipts = journal["plan"], journal["receipts"]
    tape = iter(plan["tape"])
    design, sample = lottery(plan, lambda _: next(tape, -1))
    check(list(tape) == [] and sample == plan["sample"], "draw changed")
    rule, ids = plan["rule"], plan["ids"]
    checks = rule["checks"]
    seal = head = digest(plan)
    info = dict(seal=seal, design=plan["design"], rule=rule)
    if isinstance(design, UniformAudit):
        info["uniform"] = True
    priority = "dispatch" in plan
    first = "stop_on_first" in plan
    if first:
        check(
            plan["stop_on_first"] is True and not priority and isinstance(design, SequentialAudit),
            "unexpected stopping rule",
        )
        info["stop_on_first"] = True
    if priority:
        check(
            plan["dispatch"] == "priority" and isinstance(design, SequentialAudit),
            "unexpected dispatch rule",
        )
        info.update(
            dispatch="priority", budget=design.budget, admission_order=[ids[i] for i in sample[0]]
        )
    elif isinstance(design, SequentialAudit):
        info.update(budget=design.budget, order=[ids[i] for i in sample[0]])
    else:
        info.update(budget=design.slots * len(checks), sample=[ids[i] for i in sample])
    used = 0
    pending = {}
    baseline = {}

    def passes(i, j):
        nonlocal head, used
        ticket = digest([head, ids[i], checks[j]])
        if used == len(receipts):
            pending.update(state="waiting", next=dict(ticket=ticket, trial=ids[i], check=checks[j]))
            raise _Pause
        answer = receipts[used]
        check(isinstance(answer, dict) and answer.get("ticket") == ticket, "wrong or stale ticket")
        head = digest([head, answer])
        used += 1
        if answer.get("failed") is True and answer.keys() == {"ticket", "failed"}:
            pending.update(state="incomplete", failed_ticket=ticket)
            raise _Pause
        check(
            answer.keys() == {"ticket", "baseline", "candidate"}
            and all(number(answer[k]) for k in ("baseline", "candidate")),
            "expected finite scores or an explicit failed measurement",
        )
        b, c = (Fraction(str(answer[k])) for k in ("baseline", "candidate"))
        check(baseline.setdefault(j, b) == b, "baseline changed within a paired check")
        gain = b - c if rule["direction"] == "min" else c - b
        return gain > abs(b) * Fraction(str(rule["relative"]))

    if new is not None:
        receipts.append(new)
    try:
        if priority:
            result = _dispatch(design, sample, passes)
        elif first:
            result = _first(design, sample, passes)
        elif isinstance(design, SequentialAudit):
            result = design._run(sample, passes)
        else:
            result = _assess(design, sample, len(checks), passes)
        for field in ("qualified", "failed"):
            result[field] = [ids[i] for i in result[field]]
        met = first and bool(result["qualified"])
        pending.update(result, state="target_met" if met else "complete")
    except _Pause:
        pass
    check(used == len(receipts), "unexpected response after audit stopped")
    if new is None:
        check(head == journal["head"], "journal head changed")
    else:
        journal["head"] = head
    return {**info, **pending, "head": head, "used": used}


def execute(args):
    if args.action == "plan":
        return start(args)
    path = args.folder / "audit.json"
    if args.action == "status":
        report = replay(read(path))
        check(args.expect is None or args.expect == report["head"], "unrecognized journal head")
        return report
    answer = read(args.response)
    check(isinstance(answer, dict), "expected a ticket response")
    check(path.is_file(), "missing frozen audit")
    with exclusive(args.folder):
        journal = read(path)
        report = replay(journal)
        check(report["state"] == "waiting", "audit stopped")
        result = replay(journal, answer)
        atomic(path, journal)
        return result
