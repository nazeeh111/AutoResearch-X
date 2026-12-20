"""Spend the last clean start on a discovery or an audit of the rejected pool.

All trials must cost the same to confirm from scratch. Run the draw before the
release freeze. A hit is binary. The mean estimator is unbiased over draws
even if every input forecast is wrong. See study/census.md for the derivation.
"""

from math import fsum, isfinite, sqrt


def audit_weights(incumbent, rejected, *, inflation=2.0):
    """Maximize predicted hits at bounded worst-case variance.

    Return probabilities for the last incumbent followed by each reject.
    inflation=1 inspects a uniformly chosen reject with certainty. At 2, the
    worst-case second moment around 1/2 matches auditing uniformly half the time.
    """
    scores = tuple(rejected)
    n = len(scores)
    if (
        not n
        or not isfinite(inflation)
        or inflation < 1
        or not all(0 <= x <= 1 for x in (incumbent, *scores))
    ):
        raise ValueError("need a nonempty rejection pool, probabilities and inflation >= 1")
    peak = max(scores)
    if inflation == 1 or (min(scores) == peak and incumbent < peak):
        return (0.0, *((1 / n,) * n))
    if min(scores) == peak:
        return (1 - 1 / inflation, *((1 / inflation / n,) * n))

    # For any ceiling d above all scores, Cauchy-Schwarz bounds achievable
    # reward by d - (sum sqrt(d - score_i))^2 / (inflation * n^2).
    limit = inflation * n * n
    if not isfinite(limit):
        raise OverflowError("inflation exceeds floating-point range for this pool")
    if incumbent > peak:
        roots = [sqrt(incumbent - p) for p in scores]
        total = fsum(roots)
        # Divide comparable quantities first to retain support for tiny gaps.
        w = tuple((total / r) / limit for r in roots)
        if fsum(w) <= 1:
            return (1 - fsum(w), *w)

    # All mass goes to rejects. Search for d = peak + gap. Normalize the
    # score range first so near-tied forecasts still give a stable solution.
    span = peak - min(scores)
    losses = [(peak - p) / span for p in scores]

    def weights(gap):
        roots = [sqrt(gap + loss) for loss in losses]
        inv = [1 / r for r in roots]
        return fsum(roots) * fsum(inv), inv

    lo, hi = 0.0, 1.0
    while weights(hi)[0] > limit:
        hi *= 2
    while weights(hi / 2)[0] <= limit:
        hi /= 2
        if hi < 1e-306:
            raise OverflowError("insufficient precision for the requested probabilities")
    for _ in range(60):
        mid = (lo + hi) / 2
        if weights(mid)[0] > limit:
            lo = mid
        else:
            hi = mid
    _, inv = weights(hi)
    total = fsum(inv)
    return (0.0, *(v / total for v in inv))


def missed_fraction(weights, index, hit):
    """Estimate the hit fraction among *original rejects* from one recorded test.

    Index zero means the incumbent was tested. Individual estimates can lie
    outside [0,1]. Average over independent draws without clipping.
    """
    n = len(weights) - 1
    if (
        n < 1
        or type(index) is not int
        or not 0 <= index <= n
        or type(hit) is not bool
        or not 0 <= weights[0] <= 1
        or not all(0 < w <= 1 for w in weights[1:])
        or abs(fsum(weights) - 1) > 1e-10
        or weights[index] <= 0
    ):
        raise ValueError("invalid audit distribution, index or hit")
    return 0.5 if index == 0 else 0.5 + (hit - 0.5) / (n * weights[index])
