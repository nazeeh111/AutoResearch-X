"""Parse the native five-column validation log. Descriptions stay private."""

import math
import re

HEADER = "commit\tval_bpb\tmemory_gb\tstatus\tdescription"


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def parse(data):
    """The five columns are unquoted. Never execute or export the description."""
    lines = data.decode("utf-8-sig").splitlines()
    require(len(lines) >= 2 and lines[0] == HEADER, "expected the results.tsv header and baseline")
    rows = []
    for index, line in enumerate(lines[1:]):
        where = f"invalid upstream record on line {index + 2}"
        values = line.split("\t")
        require(len(values) == 5, where)
        commit, loss, memory, status, _ = values
        require(
            (index == 0 and commit == "baseline") or re.fullmatch("[0-9a-f]{7,40}", commit),
            where,
        )
        require(index != 0 or status == "keep", "first entry must be a kept baseline")
        require(status in ("keep", "discard", "crash"), where)
        for field in (loss, memory):
            require(
                re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", field) and math.isfinite(float(field)), where
            )
        score = float(loss)
        require((score == 0) == (status == "crash"), where)
        rows.append((commit, score, float(memory), status))
    return rows


def rejects(raw):
    """Discarded commit IDs by increasing validation loss. Preserve log order at ties."""
    rows = parse(raw)
    ids = sorted(r[0] for r in rows)
    require(not any(b.startswith(a) for a, b in zip(ids, ids[1:])), "ambiguous commit ID")
    return [r[0] for r in sorted(rows, key=lambda r: r[1]) if r[3] == "discard"]
