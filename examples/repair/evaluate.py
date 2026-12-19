"""Operator adapter for Repair Loop's public, in-memory departure lookup."""

import hashlib
import json
import random
import sys
from pathlib import Path

CHECKS = {
    "__init__.py": "a5a008729c90f421621331fa55c4178242f6f731a1a2cc0c8313390b72263b7f",
    "application.py": "6484e51d390fa82cb969038fe5f8ad07468d6ba8578f5315ea109aa93d1a5f1f",
    "core.py": "c7ffbcf34c74d358dd64f2ccf22c6bd2d228c6c1cbfe187fcf2bbee47d05db56",
}
folder = Path(__file__).resolve().parents[2] / "work/repair"
for name, expected in CHECKS.items():
    raw = (folder / "repair_loop" / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Repair Loop source mismatch")
sys.path.insert(0, str(folder))
from repair_loop.application import DEFAULT, configuration, execute  # noqa: E402


def request(seed, split, i):
    rng = random.Random(f"{seed}/{split}/{i}")
    place = f"Pier {rng.randrange(100, 10000)}"
    query = place + " departure"
    key = f"F/{rng.randrange(100000)}"
    encoded = key.replace("/", "%2F") if rng.random() < 0.5 else key
    when = f"{rng.randrange(24):02d}:{rng.randrange(60):02d}"
    # Shift the stale prefix length and page depth in the second setting.
    size = 4 if split == "transfer" else 2
    stale = [{"title": query, "key": f"old{j}", "ref": "old"} for j in range(rng.randrange(size))]
    docs = stale + [{"title": place, "key": encoded, "ref": encoded}]
    pages = [{f"other{j}": "closed"} for j in range(rng.randrange(size))] + [{key: when}]
    return {"query": query, "entity": place, "documents": docs, "pages": pages}, when


def evaluate(job):
    r = job["recipe"]
    cfg = configuration(
        {
            **DEFAULT,
            "code.argument": r["argument"],
            "retrieval.depth": r["depth"],
            "tool.pages": r["pages"],
            "retrieval.rank": r["rank"],
        }
    )
    hits = round(job.get("previous_score", 0) * job["start"])
    for i in range(job["start"], job["end"]):
        payload, expected = request(job["seed"], job["split"], i)
        hits += execute(payload, cfg)["output"] == expected
    return hits / job["end"]


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps({"score": evaluate(json.loads(line))}), flush=True)
