"""Read-only eligibility record and a bounded launcher for Karpathy's exact baseline."""

import argparse
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from prepare import WORK, blob, fetch, put

UPSTREAM = "228791fb499afffb54b46200aca536f79142f117"
PIN = {
    "prepare.py": "4f2ba9cbb8ba8c4a3d35be405a913e2f3be3af9aea103ed52ef7b2a662058150",
    "train.py": "2954175f4ac42ad65164aef40910ef953789abcd05a5cc886ac9ba5a00814414",
    "program.md": "86cf987a5c381e46eefe0d0a82765223fd766d8d7acdc2afacfbbce15ecacece",
    "uv.lock": "03174c5cce6387418c5b6cc9bbe8f71ad0ae1e1d6fedeaecae5cdcf7321da0a3",
    "pyproject.toml": "675c150a9e0769f0e39a43eb7d836934266fa348d6e2403521f1ff99f9b9f1af",
}


def materialize(repo):
    root = WORK / "exact-baseline"
    for file, sha in PIN.items():
        data = blob(repo, UPSTREAM, file)
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("unexpected upstream content")
        put(root / file, data)
    put(root / ".python-version", blob(repo, UPSTREAM, ".python-version"))
    return root


def bounded(args, root, seconds):
    cmd = ["uv", "run", "--frozen"]
    if not args.run:
        cmd.extend(["--offline", "--python", sys.executable])
    cmd.append("train.py")
    env = {
        **os.environ,
        "UV_CACHE_DIR": str(WORK / "upstream-cache"),
        "UV_PROJECT_ENVIRONMENT": str(WORK / "upstream-venv"),
    }
    start = time.monotonic()
    with (WORK / "exact-launch.log").open("wb") as log:
        proc = subprocess.Popen(
            cmd, cwd=root, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True
        )
        try:
            status = proc.wait(timeout=seconds)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise
    raw = (WORK / "exact-launch.log").read_bytes()
    return status, raw, time.monotonic() - start


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path)
    p.add_argument(
        "--run", action="store_true", help="launch unchanged training on a prepared NVIDIA host"
    )
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists() or not 1 <= args.timeout <= 3600:
        p.error("choose an unused output path and a timeout in [1,3600]")
    root = materialize(args.repo or fetch("karpathy/autoresearch", UPSTREAM))
    report = {
        "upstream": UPSTREAM,
        "files": PIN,
        "os": platform.system(),
        "arch": platform.machine(),
        "timeout_s": args.timeout,
        "changed_source": False,
        "role": "unchanged training baseline",
    }
    try:
        import torch

        report.update(
            cuda_devices=torch.cuda.device_count(),
            torch=torch.__version__,
            cuda_available=torch.cuda.is_available(),
            mps_available=torch.backends.mps.is_available(),
        )
    except ImportError:
        report.update(cuda_available=None)
    # The default probe never starts training on an otherwise eligible platform.
    if args.run or platform.system() == "Darwin":
        status, raw, wall = bounded(args, root, args.timeout)
        report.update(exit_status=status, wall_s=wall)
        val = re.search(rb"^val_bpb:\s+([0-9.]+)", raw, re.MULTILINE)
        if status == 0 and val and args.run:
            report.update(status="measured", val_bpb=float(val.group(1)))
        elif b"torch==2.9.1+cu128" in raw and b"current platform" in raw:
            report.update(
                status="ineligible", reason="The locked CUDA wheel has no build for this platform."
            )
        else:
            report.update(status="failed", reason="See the private launcher log.")
    else:
        report.update(status="unchecked", reason="Use --run only on a prepared NVIDIA host.")
    for name, sha in PIN.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != sha:
            raise ValueError("upstream drift after execution")
    target = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    put(args.out, (target + "\n").encode())
    print(target)
    if args.run and report["status"] != "measured":
        raise SystemExit(3)


if __name__ == "__main__":
    main()
