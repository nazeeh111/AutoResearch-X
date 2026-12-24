"""Resume the registered comparison without replacing a timing receipt."""

import argparse

from study import openers as op


def resume(root, action):
    with op.exclusive(root):
        choices = root / "choices.json.gz"
        if action == "freeze" and choices.exists():
            # Reconstruct selections using only development data. In particular
            # a restart between freeze and assessment must never open the exam.
            source = op.binding(root)
            stages, _ = op.chain(root, "screen")
            data, _ = op.search(stages)
            op.require(op.binding(root) == source, "changed population policy")
            seal = op.persist(choices, dict(source=source, **data), None, save=False)
            print("verified existing choices", seal)
            return
        if action == "score" and (root / "opponents.json.gz").exists():
            action = "verify"
        op.run(root, action)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("freeze", "score", "verify", "compare"), nargs="?", default="verify"
    )
    action = parser.parse_args().action
    if action == "verify":
        op.run(op.PUBLIC, action)
    else:
        resume(op.LOCAL, action)
