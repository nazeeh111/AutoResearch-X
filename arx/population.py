"""Only the reviewed, pinned subset may be imported for population selection."""

from collections.abc import MutableSet
from pathlib import Path

from .common import check, digest

PINS = {
    "config.py": "b24e959febdd6c6c081c7592e27c5a32521b0bf4cee1f922e91294981e12ffba",
    "database.py": "5389f9873586331e7eb95ad72ed80b5a3fb542ca17065898260036c270640d4a",
    "population.py": "4d24adef0d55d215cc043547c13a9723eb0fa2ca1fcd605daef0e107fec64558",
    "utils/code_utils.py": "0e3c5d0e4cf133ddeacd858c2ad69a243b98721813cc9ce404c3b10488bddf96",
    "utils/metrics_utils.py": "f5b4d9861946db4c45f62d216c2b936d9789c94ac874e486fe014e7eed884340",
    "__init__.py": digest(b""),
    "utils/__init__.py": digest(b""),
}


def verify_population(folder):
    check(folder, "prepare OpenEvolve with scripts/prepare.py archive and pass --population")
    root = Path(folder) / "openevolve"
    for name, key in PINS.items():
        check(digest((root / name).read_bytes()) == key, "population code mismatch")
    return digest(PINS)


class OrderedMembers(MutableSet):
    """Membership with insertion order, independent of random object names and hash seeds."""

    def __init__(self, items=()):
        self.members = dict.fromkeys(items)

    def __contains__(self, key):
        return key in self.members

    def __iter__(self):
        return iter(self.members)

    def __len__(self):
        return len(self.members)

    def add(self, key):
        self.members[key] = None

    def discard(self, key):
        self.members.pop(key, None)

    def copy(self):
        return type(self)(self)

    def intersection_update(self, other):
        for key in list(self):
            if key not in other:
                self.discard(key)


def ordered_database(database_type, config):
    """Keep upstream policies intact while fixing iteration order and migration identity.

    In the pinned library, migrants receive fresh UUIDs and timestamps. Sampling
    from a set can then change even when the supplied random seed is fixed.
    All changes are local to this in-memory database instance.
    """

    class Archive(database_type):
        def __init__(self, configuration):
            self.migrations = 0
            super().__init__(configuration)
            self.archive = OrderedMembers(self.archive)
            self.islands = [OrderedMembers(x) for x in self.islands]

        def add(self, program, *args, **kwargs):
            if program.metadata.get("migrant"):
                # Inputs are sNNN with timestamp equal to their zero-based position.
                # Migrant copies sort after the inputs on a timestamp tie-break.
                self.migrations += 1
                program.id = f"migration-{self.migrations:08d}"
                program.timestamp = 1_000_000_000 + self.migrations
            return super().add(program, *args, **kwargs)

    return Archive(config)
