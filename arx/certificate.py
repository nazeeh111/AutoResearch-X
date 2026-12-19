"""Independent, standard-library checker copied into an X/Z Factor evidence directory."""

import hashlib
import json
import math
import sys
from pathlib import Path


def check(packet):
    raw = Path("pairs.json").read_bytes()
    goal = Path("objective.txt").read_text()
    proof = json.loads(raw)
    sha = hashlib.sha256(raw).hexdigest()
    if packet["objective"] != goal or sha not in goal:
        raise ValueError("Different objective or evidence")
    answer = packet["response"]
    certificate = answer["certificate"]
    if certificate["sha256"] != sha or certificate["head"] != proof["head"]:
        raise ValueError("Different ledger or evidence")
    n = proof["seeds"]
    if type(n) is not int or n < 5 or proof["direction"] not in ("min", "max"):
        raise ValueError("Invalid rule")
    if set(proof["pairs"]) != {"final", "transfer"} or proof["margin"] < 0:
        raise ValueError("Missing setting or margin")
    sign = 1 if proof["direction"] == "min" else -1
    accepted = True
    for rows in proof["pairs"].values():
        if len(rows) != n or len({r["seed"] for r in rows}) != n:
            raise ValueError("Unmatched seeds")
        for item in rows:
            gain = sign * (float(item["baseline"]) - float(item["candidate"]))
            if not math.isfinite(gain):
                raise ValueError("Invalid score")
            accepted &= gain > proof["margin"]
    verdict = "promote" if accepted else "retain"
    if verdict != certificate["verdict"]:
        raise ValueError("Gate disagrees with claim")
    return {
        "status": "verified",
        "verified_claim": f"Given the supplied scores the paired rule returns {verdict}.",
        "detail": f"Independently checked {2 * n} pairs against the strict gain margin.",
    }


if __name__ == "__main__":
    try:
        output = check(json.load(sys.stdin))
    except (TypeError, KeyError, ValueError, OSError) as e:
        output = {"status": "unresolved", "detail": str(e)}
    print(json.dumps(output))
