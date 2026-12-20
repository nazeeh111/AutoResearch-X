"""Portable final checkpoints and independent CPU rescoring from tensor values.

The ZIP whitelist contains only exact final checkpoints referenced by released
roles. A development checkpoint, stale tensor or extra member causes rejection.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import struct
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from arx.audit import replay  # noqa: E402
from arx.common import atomic, check, decode, digest, number, read  # noqa: E402
from arx.contract import NEURAL  # noqa: E402
from arx.ledger import Ledger  # noqa: E402
from arx.provenance import engine  # noqa: E402

EVIDENCE = ROOT / "evidence"


def tensors(raw, step, *, width=48, depth=2):
    """Check the complete state layout for the two released architectures."""
    check((width, depth) in ((48, 2), (64, 3)), "unregistered shape")
    check(8 < len(raw) < (1_000_000 if width == 48 else 2_000_000), "checkpoint size")
    size = struct.unpack_from("<Q", raw)[0]
    check(0 < size < 65536, "header size")
    head = decode(raw[8 : 8 + size])
    body = memoryview(raw)[8 + size :]
    weights = {"embedding.weight": [256, width], "head.weight": [256, width]}
    for i in range(depth):
        for layer, shape in {
            "qkv": [3 * width, width],
            "projection": [width, width],
            "up": [3 * width, width],
            "down": [width, 3 * width],
        }.items():
            weights[f"layers.{i}.{layer}.weight"] = shape
    spec = {"at": ("I64", [])}
    for key, shape in weights.items():
        for prefix in ("w", "exp_avg", "exp_avg_sq"):
            spec[prefix + "." + key] = ("F32", shape)
        spec["step." + key] = ("F32", [])
    check(set(head) == set(spec), "unknown or missing tensor")
    end = 0
    for key, obj in sorted(head.items(), key=lambda item: item[1]["data_offsets"][0]):
        dtype, shape = spec[key]
        a, b = obj["data_offsets"]
        count = math.prod(shape) * (8 if dtype == "I64" else 4)
        check(
            set(obj) == {"dtype", "shape", "data_offsets"}
            and obj["shape"] == shape
            and obj["dtype"] == dtype
            and a == end
            and b == a + count
            and b <= len(body),
            "invalid tensor layout",
        )
        if not shape:
            check(
                struct.unpack_from("<q" if dtype == "I64" else "<f", body, a)[0] == step,
                "checkpoint horizon mismatch",
            )
        end = b
    check(end == len(body), "unaccounted bytes")


def jobs(panel, *, checked=False):
    header = read(panel / "study.json")
    check(header["plan"]["evaluator"] in NEURAL, "use a neural panel")
    if panel.name in ("readout", "outage"):
        if panel.name == "outage":
            from outage import verify_records
        else:
            from readout import verify_records

        reports = verify_records(panel)
        origin = digest(read(panel / "freeze.json"))
    else:
        reports = read(panel / "decisions.json") if checked else replay(panel)
        origin = digest(header)
    grouped = defaultdict(list)
    for arm in sorted(reports):
        log = Ledger(panel, arm, origin)
        check(log.head == reports[arm]["head"], "inconsistent trial head")
        for row in log.rows:
            if row["phase"] != "confirm" or "error" in row:
                continue
            # Preserve completed roles even if another seed timed out. A usable
            # measurement is not by itself a complete deployment decision.
            check(
                row["start"] == 0
                and row["split"] in ("final", "transfer")
                and row["end"] == row["horizon"],
                "expected a complete held-out job",
            )
            grouped[row["checkpoint"]].append((arm, row))
    check(grouped, "no completed confirmation weights")
    return header, grouped


def make_zip(source, archive, header, grouped):
    check(read(source / "study.json") == header, "private study differs")
    check(not archive.exists(), "choose a new output archive")
    archive.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for key, entries in sorted(grouped.items()):
            arm, row = entries[0]
            path = source / "private" / arm / (key + ".safetensors")
            check(not path.is_symlink() and path.is_file(), "missing tensor")
            raw = path.read_bytes()
            check(digest(raw) == key, "checkpoint changed")
            tensors(raw, row["end"])
            info = zipfile.ZipInfo("checkpoints/" + key + ".safetensors")
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw)


def score(raw, row, data):
    """Use a separate double-precision log-softmax reduction on the final targets."""
    import torch
    from safetensors.torch import load

    from arx.training import Decoder, batches

    values = load(raw)
    check(all(bool(torch.isfinite(v).all()) for v in values.values()), "nonfinite tensor")
    model = Decoder(row["recipe"])
    model.load_state_dict({k[2:]: v for k, v in values.items() if k.startswith("w.")})
    model.eval()
    batch, _, split = batches({**row, "device": "cpu"}, data)
    x, y = batch(split, 0)
    with torch.inference_mode():
        logits = model(x)[:, -y.size(1) :].double()
        logp = logits.log_softmax(-1).gather(2, y.unsqueeze(2))
        observed = -math.fsum(logp.flatten().tolist()) / (logp.numel() * math.log(2))
        if row["task"] == "trace-rtl":
            # Autoregressive decode with no answer bits in the first prefix.
            stream = x[:, : x.size(1) - 7]
            for _ in range(8):
                pred = model(stream)[:, -1]
                bit = (pred[:, 49] > pred[:, 48]).long() + 48
                stream = torch.cat((stream, bit[:, None]), dim=1)
            valid = stream[:, -8:] == y
            check(
                int(valid.all(dim=1).sum()) == row["details"]["exact"]
                and int(valid.sum())
                == round(row["details"]["truth_table_accuracy"] * valid.numel()),
                "circuit outcomes differ",
            )
    check(abs(observed - row["score"]) <= 1e-6, "independent held-out score differs")
    return observed


def inspect_zip(archive, grouped, data, *, rescore):
    if rescore:
        import torch

        torch.set_num_threads(1)
    results = {}
    with zipfile.ZipFile(archive) as z:
        check(
            z.namelist() == ["checkpoints/" + k + ".safetensors" for k in sorted(grouped)],
            "unexpected checkpoint inventory",
        )
        for index, (key, entries) in enumerate(sorted(grouped.items())):
            zipinfo = z.getinfo("checkpoints/" + key + ".safetensors")
            check(
                zipinfo.compress_type == zipfile.ZIP_STORED
                and zipinfo.file_size < 1_000_000
                and zipinfo.external_attr == 0o100644 << 16,
                "archive member metadata",
            )
            raw = z.read(zipinfo)
            check(digest(raw) == key, "saved weight differs")
            tensors(raw, entries[0][1]["end"])
            if rescore:
                for arm, row in entries:
                    results[arm + "/" + row["id"]] = score(raw, row, data)
            if (index + 1) % 50 == 0:
                print(f"Verified {index + 1} of {len(grouped)} distinct states", flush=True)
    return results


def check_index(header, groups, meta):
    expected = {arm + "/" + row["id"]: row for entries in groups.values() for arm, row in entries}
    check(
        meta["header"] == digest(header)
        and meta["distinct_files"] == len(groups)
        and meta["jobs"] == len(expected) == len(meta["scores"])
        and meta["roles"] == {k: r["checkpoint"] for k, r in expected.items()},
        "changed weight-to-job mapping",
    )
    errors = [abs(meta["scores"][k] - r["score"]) for k, r in expected.items()]
    check(
        max(errors) == meta["max_error"] <= 1e-6 and number(meta["audit_s"], 0),
        "inconsistent held-out scores",
    )


def run(panel, archive, source, receipt, data, rescore=False):
    header, grouped = jobs(panel)
    start = time.monotonic()
    if source:
        check(not receipt.exists(), "prior receipt exists")
        make_zip(source, archive, header, grouped)
    with archive.open("rb") as fp:
        key = hashlib.file_digest(fp, "sha256").hexdigest()
    if not source:
        record = read(receipt)
        check_index(header, grouped, record)
        check(
            record["archive_sha256"] == key and record["bytes"] == archive.stat().st_size,
            "archive differs from the published receipt",
        )
    if source or rescore:
        engine(header, cold=True)
    observed = inspect_zip(archive, grouped, data, rescore=bool(source or rescore))
    if source:
        roles = {arm + "/" + row["id"]: row for entries in grouped.values() for arm, row in entries}
        record = {
            "header": digest(header),
            "archive_sha256": key,
            "bytes": archive.stat().st_size,
            "distinct_files": len(grouped),
            "jobs": len(roles),
            "scores": observed,
            "roles": {k: r["checkpoint"] for k, r in roles.items()},
            "max_error": max(abs(r["score"] - observed[k]) for k, r in roles.items()),
            "audit_s": time.monotonic() - start,
        }
        check_index(header, grouped, record)
        atomic(receipt, record)
    elif rescore:
        check(
            all(abs(record["scores"][k] - v) <= 1e-6 for k, v in observed.items()),
            "independent scores differ from published recheck",
        )
    print({k: v for k, v in record.items() if k not in ("roles", "scores")})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("panel", choices=["bytes", "rtl", "followup", "readout", "outage"])
    p.add_argument("archive", type=Path)
    p.add_argument(
        "--build-from", type=Path, help="operator-owned private study with the published jobs"
    )
    p.add_argument("--data", type=Path, default=ROOT / "work/data")
    p.add_argument("--rescore", action="store_true", help="recompute every score on CPU")
    args = p.parse_args()
    run(
        EVIDENCE / args.panel,
        args.archive,
        args.build_from,
        EVIDENCE / "weights" / (args.panel + ".json"),
        args.data,
        args.rescore,
    )
