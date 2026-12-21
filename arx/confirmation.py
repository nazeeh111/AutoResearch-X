"""Reassign tests after a conclusive failure. A sealed assessor owns this loop."""

from .common import check, digest


def confirmation_queue(order, slots, pairs, passes_pair, *, minimum=1):
    """Check a frozen priority order at exactly slots * len(pairs) paired comparisons.

    Each job costs the same. Every pair must win for a candidate to qualify.
    passes_pair(trial, pair) returns a bool only to the assessor. The caller
    must commit both orders first and apply any additional aggregate gate to
    the survivors. No decision here can promote a patch.
    """
    order, pairs = tuple(order), tuple(pairs)
    check(
        type(slots) is int and 0 < slots <= len(order) == len(set(order)),
        "invalid queue or reserve",
    )
    k = len(pairs)
    check(type(minimum) is int and 1 <= minimum <= k == len(set(pairs)), "invalid pair order")
    seal = digest([order, slots, pairs, minimum])
    jobs, skipped, started, survivors = [], [], [], []
    capacity = slots * k

    def ask(i, j):
        value = passes_pair(i, j)
        check(type(value) is bool, "the confirmation service must return a Boolean witness")
        jobs.append((i, j, value))
        return value

    for i in order:
        if capacity - len(jobs) < k:
            break
        started.append(i)
        ok = True
        for t, j in enumerate(pairs, 1):
            ok = ask(i, j) and ok
            if not ok and t >= minimum:
                skipped.extend((i, z) for z in pairs[t:])
                break
        if ok:
            survivors.append(i)
    # The remaining budget cannot cover another success. Spend it on missing
    # measurements of already failed cases in a predetermined diagnostic order.
    diagnostics = capacity - len(jobs)
    for i, j in skipped[:diagnostics]:
        ask(i, j)
    check(len(jobs) == capacity and len(started) >= slots, "incomplete confirmation accounting")
    return {
        "seal": seal,
        "started": started,
        "survivors": survivors,
        "diagnostics": diagnostics,
        "jobs": jobs,
    }
