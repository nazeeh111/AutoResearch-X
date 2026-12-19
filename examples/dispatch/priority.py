"""A shop dispatch rule. Higher priority runs first."""

AGING = 1.0  # minutes since arrival
DEADLINE = 0.0
RATE = 0.0
SIZE = 0.0


def priority(age, duration, slack, importance):
    return AGING * age - DEADLINE * slack + RATE * importance / duration - SIZE * duration
