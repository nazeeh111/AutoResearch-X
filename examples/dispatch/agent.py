"""Example JSON-lines agent. Only declared constants can be proposed."""

import json
import random
import sys

for line in sys.stdin:
    message = json.loads(line)
    rng = random.Random(message["seed"])
    leader = min(message["observations"], key=lambda obs: obs["score"])["values"].copy()
    # Combine an importance-per-minute term with clock pressure, then ablate them.
    if len(message["observations"]) == 2:
        leader.update(AGING=0.1, DEADLINE=0.25, RATE=100.0, SIZE=1.0)
    else:
        field = rng.choice(sorted(message["space"]))
        leader[field] = rng.choice([x for x in message["space"][field] if x != leader[field]])
    print(
        json.dumps(
            {
                "tokens": 0,
                "candidate": leader,
                "hypothesis": "Favor urgent high-value work over queue age",
            }
        ),
        flush=True,
    )
