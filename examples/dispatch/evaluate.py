"""Trusted reference implementation, independent of the input checkout."""

import json
import random
import sys


def evaluate_batch(recipe, seed, split, batch):
    rng = random.Random(f"{seed}/{split}/{batch}")
    jobs = []
    arrival = 0
    for seq in range(28):
        arrival += rng.randrange(1, 7 if split == "transfer" else 10)
        duration = rng.randrange(1, 12)
        due = arrival + duration + rng.randrange(5, 28)
        weight = rng.choice([1, 2, 5, 10] if split == "transfer" else [1, 1, 2, 4])
        jobs.append((arrival, duration, due, weight, seq))
    now = 0
    total = 0
    while jobs:
        now = max(now, min(r[0] for r in jobs))

        def key(job):
            t, due_time_cost, due, importance, k = job
            slack = due - now - due_time_cost
            value = (
                recipe["AGING"] * (now - t)
                - recipe["DEADLINE"] * slack
                + recipe["RATE"] * importance / due_time_cost
                - recipe["SIZE"] * due_time_cost
            )
            return value, -k

        best = max((j for j in jobs if j[0] <= now), key=key)
        jobs.remove(best)
        now += best[1]
        total += best[3] * max(0, now - best[2])
    return total / 28


if __name__ == "__main__":
    for line in sys.stdin:
        trial = json.loads(line)
        score = trial["start"] * trial.get("previous_score", 0.0)
        for i in range(trial["start"], trial["end"]):
            score += evaluate_batch(trial["recipe"], trial["seed"], trial["split"], i)
        print(json.dumps({"score": score / trial["end"]}), flush=True)
