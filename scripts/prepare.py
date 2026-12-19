"""Pin public inputs without importing or running the fetched repositories."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

TEXT = "6f9487a6fe5b420b7ca9afb0d7c078e37c1d1b4e"
TEXT_DIGEST = "86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed"
OE = "96550a8c5d567ae074842db13bcab5c59ef30b80"
ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"


def blob(repo, commit, path):
    return subprocess.check_output(["git", "-C", repo, "cat-file", "blob", f"{commit}:{path}"])


def fetch(owner, commit):
    path = WORK / owner.split("/")[1]
    if not path.exists():
        subprocess.run(["git", "init", "-q", path], check=True)
    if subprocess.run(
        ["git", "-C", path, "cat-file", "-e", commit + "^{commit}"], stderr=subprocess.DEVNULL
    ).returncode:
        subprocess.run(
            ["git", "-C", path, "fetch", "--depth=1", f"https://github.com/{owner}.git", commit],
            check=True,
        )
    return path


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing input differs: {path.name}")
    else:
        with path.open("xb") as out:
            out.write(data)


def text():
    root = fetch("karpathy/char-rnn", TEXT)
    data = blob(root, TEXT, "data/tinyshakespeare/input.txt")
    if hashlib.sha256(data).hexdigest() != TEXT_DIGEST:
        raise ValueError("corpus digest")
    # The custodian alone partitions the raw input. Neither scores nor sample
    # previews cross this boundary. Consumers open only their assigned bytes.
    bounds = [0, 600000, 680000, 900000, 1000000, len(data)]
    names = ["train", "dev", "transfer_train", "final", "transfer"]
    digests = {}
    for i, name in enumerate(names):
        chunk = data[bounds[i] : bounds[i + 1]]
        put(WORK / "data" / name, chunk)
        digests[name] = hashlib.sha256(chunk).hexdigest()
    print(json.dumps(digests, sort_keys=True))


def archive():
    root = fetch("algorithmicsuperintelligence/openevolve", OE)
    target = WORK / "population" / "openevolve"
    # Only population selection is used. Do not load clients, prompts or API keys.
    put(target / "__init__.py", b"")
    put(target / "utils/__init__.py", b"")
    for rel in [
        "config.py",
        "database.py",
        "population.py",
        "utils/code_utils.py",
        "utils/metrics_utils.py",
    ]:
        raw = blob(root, OE, "openevolve/" + rel)
        if rel == "database.py":
            # Avoid even importing the unused network embedding client.
            old = b"        from openevolve.embedding import EmbeddingClient"
            assert raw.count(old) == 1
            raw = raw.replace(
                old,
                b"        if config.embedding_model: raise ValueError('offline')\n"
                b"        EmbeddingClient = None",
            )
        put(target / rel, raw)
    put(target / "LICENSE", blob(root, OE, "LICENSE"))
    print(f"Prepared OpenEvolve population selection at {OE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["text", "archive", "all"], default="all", nargs="?")
    args = parser.parse_args()
    if args.what in ("text", "all"):
        text()
    if args.what in ("archive", "all"):
        archive()
