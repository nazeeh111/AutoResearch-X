"""Price optional proxy observations against a protected confirmation budget."""

from math import fsum, isfinite

from .common import check, digest


def proxy_plan(order, joint, budget, *, price, setup=0, allow_proxy=True):
    """Compile a fixed-order decision table without observing any new outcomes.

    One proxy costs a credit, plus setup once. Each required comparison costs
    price credits. For each trial, joint[trial] contains two probability rows,
    for a negative or positive proxy. The K+1 columns give joint mass for
    failure on pair 1, ..., K or success on the entire battery. Include any
    aggregate threshold in the last pair. The two rows together sum to one.

    The recursion assumes conditional independence between different trials.
    It is exact under that model for this order. Its budget holds for all
    outcomes, including unseen ones.
    """
    order = tuple(order)
    check(order and len(set(order)) == len(order), "need a fixed order of unique trials")
    check(
        all(type(x) is int for x in (budget, price, setup))
        and price > 0
        and min(setup, budget) >= 0,
        "invalid prices",
    )
    check(type(allow_proxy) is bool, "invalid proxy option")
    k = len(joint[order[0]][0]) - 1
    check(k > 0, "empty confirmation")
    prices = [price * i for i in range(1, k + 1)] + [price * k]
    # Each layer keeps only the next candidate's expected values. The released
    # decision table contains letters, not a model or executable candidate.
    later = [[0.0] * (budget + 1) for _ in range(2)]
    table = []
    for i in reversed(order):
        rows = joint[i]
        check(len(rows) == 2 and all(len(row) == k + 1 for row in rows), "wrong probability shape")
        check(
            all(isfinite(p) and 0 <= p <= 1 for row in rows for p in row)
            and abs(fsum(map(fsum, rows)) - 1) < 1e-10,
            "invalid joint probability",
        )
        marginal = [a + b for a, b in zip(*rows)]
        mass = list(map(fsum, rows))

        def reward(p, b, values):
            # Final success always costs the whole battery.
            return p[-1] + fsum(q * values[b - t] for q, t in zip(p, prices))

        stage = []
        now = []
        for opened in (0, 1):
            cost = 1 + (0 if opened else setup)
            actions = []
            values = later[opened].copy()
            for b in range(k * price, budget + 1):
                value = reward(marginal, b, later[opened])
                action = "T"
                if values[b] > value + 1e-12:
                    action, value = "S", values[b]
                if allow_proxy and b >= cost + k * price:
                    # Do not divide by tiny probabilities when conditioning.
                    direct = [reward(p, b - cost, later[1]) for p in rows]
                    skip = [q * later[1][b - cost] for q in mass]
                    take = [v >= w for v, w in zip(direct, skip)]
                    both = fsum(max(v, w) for v, w in zip(direct, skip))
                    if both > value + 1e-12:
                        check(take[0] != take[1], "uninformative proxy cannot add value")
                        action, value = ("+" if take[1] else "-"), both
                actions.append(action)
                values[b] = value
            stage.append("".join(actions))
            now.append(values)
        table.append(stage)
        later = now
    return dict(
        order=list(order),
        budget=budget,
        pairs=k,
        price=price,
        setup=setup,
        forecast=later[0][budget],
        actions=table[::-1],
    )


def follow_plan(plan, probe, passes):
    """Execute a sealed table with Boolean observations, returning a full debit trail.

    probe(i) evaluates the proxy and pays the one-time baseline on its first use.
    passes(i,j) checks one necessary pair. The assessor keeps this transcript
    private until every campaign is complete. Return no feedback to search.
    """
    seal = digest(plan)
    b = plan["budget"]
    k, price, setup = plan["pairs"], plan["price"], plan["setup"]
    check(
        all(type(x) is int for x in (b, k, price, setup))
        and min(b, setup) >= 0
        and min(k, price) > 0,
        "invalid prices",
    )
    order = plan["order"]
    check(len(order) == len(set(order)) == len(plan["actions"]), "invalid frozen order")
    width = max(0, b - k * price + 1)
    check(
        all(
            len(stage) == 2
            and all(
                isinstance(row, str) and len(row) == width and set(row) <= set("ST+-")
                for row in stage
            )
            for stage in plan["actions"]
        ),
        "invalid decision table",
    )
    opened = False
    jobs, queries, confirmed = [], [], []
    for i, stage in zip(order, plan["actions"]):
        if b < k * price:
            break
        decision = stage[int(opened)][b - k * price]
        if decision == "S":
            continue
        if decision != "T":
            cost = 1 + (0 if opened else setup)
            check(b - cost >= k * price, "cannot fund completion")
            b -= cost
            opened = True
            value = probe(i)
            check(type(value) is bool, "proxy must be Boolean")
            queries.append((i, value, decision, cost))
            if value != (decision == "+"):
                continue
        for j in range(k):
            b -= price
            won = passes(i, j)
            check(type(won) is bool, "expected a Boolean witness")
            jobs.append((i, j, won))
            if not won:
                break
        else:
            confirmed.append(i)
    return dict(seal=seal, jobs=jobs, queries=queries, confirmed=confirmed, unspent=b)
