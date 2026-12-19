"""A deployable online packer. Each item must be placed before the next arrives."""

import operator

# The initial expression is (0 - index) + (0 + 0), which implements first fit.
A = "zero"
B = "index"
C = "zero"
D = "zero"
LEFT = "sub"
RIGHT = "add"
ROOT = "add"

OPS = {"add": operator.add, "sub": operator.sub, "mul": operator.mul, "min": min, "max": max}


def priority(index, free, count, size):
    gap = free - size
    x = {
        "zero": 0,
        "index": index,
        "free": free,
        "gap": gap,
        "size": size,
        "count": count,
        "exact": int(gap == 0),
        "small": int(0 < gap < 10),
    }
    return OPS[ROOT](OPS[LEFT](x[A], x[B]), OPS[RIGHT](x[C], x[D]))


def pack(items):
    """Return the bin index for each item in stream order."""
    free, counts, result = [], [], []
    for size in items:
        if type(size) is not int or not 1 <= size <= 100:
            raise ValueError("each size must be an integer from 1 to 100")
        possible = (i for i, space in enumerate(free) if size <= space)
        index = max(
            possible, key=lambda i: priority(i, free[i], counts[i], size), default=len(free)
        )
        if index == len(free):
            free.append(100)
            counts.append(0)
        free[index] -= size
        counts[index] += 1
        result.append(index)
    return result
