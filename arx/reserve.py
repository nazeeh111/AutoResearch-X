"""Protect a separate, blind evaluation while testing a fixed list in order."""

from .common import check, digest


def reserve_tests(order, budget, prices, final_cost, passes):
    """Spend only first-stage credits and return the protected final requests.

    The caller commits the order and prices before dispatch. passes(i,j)
    performs one necessary test, returning a bool. The final such response
    must include any aggregate requirement. A failure is conclusive. No
    future validity follows from an ordinary proxy falling short.

    Final outcomes are deliberately absent from the interface. Run the
    separate evaluator after sealing all returned requests.
    """
    order, prices = tuple(order), tuple(prices)
    check(order and len(order) == len(set(order)), "unique ordered candidates required")
    check(
        type(budget) is int and budget >= 0 and type(final_cost) is int and final_cost >= 0,
        "prices and capacity are nonnegative integer credits",
    )
    check(prices and all(type(p) is int and p > 0 for p in prices), "test prices must be positive")
    request = sum(prices) + final_cost
    seal = digest([order, budget, prices, final_cost])
    paid, held = 0, 0
    qualified, depths = [], []
    for i in order:
        if budget - paid - held < request:
            break
        for j, price in enumerate(prices):
            paid += price
            won = passes(i, j)
            check(type(won) is bool, "expected Boolean decision")
            if not won:
                break
        else:
            qualified.append(i)
            held += final_cost
        depths.append(j + 1)
    return {
        "order_hash": seal,
        "depths": depths,
        "selected": qualified,
        "spent": paid,
        "reserved": held,
        "unspent": budget - paid - held,
    }
