"""Continue a saved campaign without drawing a second set of proposals."""

import time
from pathlib import Path

from .campaign import Campaign, validate_header
from .common import check, digest, read
from .study import exclusive, setup


def resume_exchange(root, repository=".", *, options=None):
    """Verify the pinned inputs and reuse the exact roster, including its original order."""
    started = time.monotonic()
    root = Path(root)
    options = options or {}
    check(
        options.keys() <= {"data", "ssh", "evaluator", "fresh_worker"},
        "a resumed search uses the original proposals",
    )
    check((root / "exchange.json").is_file(), "missing campaign")
    with exclusive(root):
        header = read(root / "exchange.json")
        validate_header(header)
        # A canonical JSON round trip sorts object keys. Repeating a mixed-radix
        # draw on reordered fields can silently assign different edits to trial IDs.
        # Campaign binds the complete saved header to the ledgers and the freeze.
        plan = header["plan"]
        expected = setup(
            plan, repository, header["base"]["commit"], options, header["seed"], ["arx"], 1
        )
        expected.update(schema="exchange-2", policies=["exchange"])
        charge = plan["budget"]["proposal_usd"] * len(header["proposals"])
        expected["proposal_usd"] = charge if header["supplied"] else 0
        check(
            digest(expected) == digest({k: header[k] for k in expected}),
            "run inputs changed",
        )
        return Campaign(root, header, options, started).run()
