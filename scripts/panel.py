"""Recreate a named panel from its exact code revision. Keeps dependencies in work/."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from prepare import ROOT, WORK, archive, fetch, text

V1 = "767fe60d1e0c8d61f4ae3dd8ea2000b0b8d1750c"
V2 = "c631955a85c5a366529c1d77f744c8074bf94fd4"
PACKING = "0cfbd9a2cff92a4b1152fc7417ca2d871c855272"
GGUF = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
LLAMA = "aa16847d7c49c1094d076dc8e1cdd2413b485a98"
PANELS = {
    "bytes": (V1, "nanochat", 41321, 6, ["all"]),
    "rtl": (V2, "rtl", 7331, 2, ["arx", "greedy", "tpe", "openevolve"]),
    "packing": (PACKING, "packing", 80207, 6, ["all"]),
    "routing": (V2, "routing", 6211, 3, ["all"]),
    "compression": (V2, "compression", 33821, 3, ["all"]),
    "repair": (V2, "repair", 6227, 2, ["all"]),
    "dispatch": (V2, "dispatch", 6200, 3, ["arx"]),
    "simulator": (V2, "simulator", 93101, 12, ["all"]),
}


def call(*args, cwd=ROOT):
    subprocess.run([str(x) for x in args], check=True, cwd=cwd)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def checkout(revision):
    runner = WORK / "runners" / revision
    if not runner.exists():
        runner.parent.mkdir(parents=True, exist_ok=True)
        call("git", "clone", "--quiet", "--no-local", "--no-checkout", ROOT, runner)
        if subprocess.run(
            ["git", "-C", runner, "cat-file", "-e", revision], stderr=subprocess.DEVNULL
        ).returncode:
            call(
                "git",
                "-C",
                runner,
                "fetch",
                "--depth=1",
                "https://github.com/nazeeh111/AutoResearch-X.git",
                revision,
            )
        call("git", "-C", runner, "checkout", "--quiet", "--detach", revision)
    if git(runner, "rev-parse", "HEAD") != revision or git(runner, "status", "--porcelain"):
        raise SystemExit("runner checkout changed")
    return runner


def environment(name, existing):
    if existing:
        if name != "dispatch" and platform.python_version() != "3.12.13":
            raise SystemExit("the measured interpreter was CPython 3.12.13")
        required = {}
        if name != "dispatch":
            required.update({"numpy": "2.5.5", "pyyaml": "6.0.4"})
        if name in ("bytes", "rtl"):
            required.update({"torch": "2.15.0", "safetensors": "0.8.0"})
        for key, value in required.items():
            if importlib.metadata.version(key) != value:
                raise SystemExit("version mismatch: " + key)
        if name != "dispatch":
            import dacite  # noqa: F401
        return Path(sys.executable)
    if not shutil.which("uv"):
        raise SystemExit("Install uv, or use --current-python in the pinned environment.")
    venv = WORK / ("lab-train" if name in ("bytes", "rtl") else "lab-tools")
    py = venv / "bin/python"
    if not py.exists():
        call("uv", "venv", "--python", "3.12.13", venv)
    if name != "dispatch":
        lock = "requirements-macos.txt" if name in ("bytes", "rtl") else "requirements-compare.txt"
        call("uv", "pip", "install", "--python", py, "-r", lock)
    return py


def model():
    weights = Path(os.environ.get("ARX_GGUF", WORK / "qwen3-0.6b.gguf")).resolve()
    if not weights.is_file():
        if "ARX_GGUF" in os.environ:
            raise SystemExit("supplied GGUF does not exist")
        temp = weights.with_suffix(".part")
        call(
            "curl",
            "--fail",
            "--location",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "--retry",
            "2",
            "--output",
            temp,
            "https://registry.ollama.ai/v2/library/qwen3/blobs/sha256:" + GGUF,
        )
        with temp.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != GGUF:
                raise SystemExit("download digest mismatch")
        temp.rename(weights)
    with weights.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != GGUF:
            raise SystemExit("model digest mismatch")
    binary = Path(os.environ.get("ARX_RANKER", WORK / "rank")).resolve()
    if not binary.exists():
        if "ARX_RANKER" in os.environ:
            raise SystemExit("missing supplied ranker")
        src = fetch("ggml-org/llama.cpp", LLAMA)
        if git(src, "status", "--porcelain") and (src / "CMakeLists.txt").exists():
            raise SystemExit("use a dedicated clean llama.cpp checkout")
        call("git", "-C", src, "checkout", "--detach", LLAMA)
        build = WORK / "llama-build"
        call(
            "cmake",
            "-S",
            src,
            "-B",
            build,
            "-DBUILD_SHARED_LIBS=ON",
            "-DGGML_METAL=OFF",
            "-DGGML_CUDA=OFF",
            "-DLLAMA_BUILD_TESTS=OFF",
            "-DLLAMA_BUILD_SERVER=OFF",
        )
        call(
            "cmake", "--build", build, "--config", "Release", "--target", "llama", "--parallel", "2"
        )
        call("sh", "scripts/build-ranker.sh", src, build)
    return ["--ranker", binary, "--weights", weights]


def reproduce(args):
    os.environ.update(
        PYTHONHASHSEED="0",
        VECLIB_MAXIMUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        UV_CACHE_DIR=str(WORK / "uv-cache"),
    )
    revision, example, seed, repeats, policies = PANELS[args.name]
    if args.followup:
        if args.name != "bytes":
            raise SystemExit("the follow-up is a byte panel")
        seed, repeats = 41322, 1
        args.current_controller = True
    root = checkout(revision)
    py = environment(args.name, args.current_python)
    extra = []
    if args.name in ("bytes", "compression"):
        text()
        extra.extend(["--data", WORK / "data"])
    if args.name != "dispatch":
        archive()
        extra.extend(["--population", WORK / "population"])
    if args.name == "bytes":
        extra.extend(model())
    if args.name in ("dispatch", "repair", "packing"):
        extra.extend(["--evaluator", f"examples/{example}/evaluate.py"])
    if args.name == "dispatch":
        extra.extend(["--agent", "examples/dispatch/agent.py"])
    if args.name == "repair":
        connectors = [py, "-B", "scripts/connect.py"]
        for flag in ("repair", "factor"):
            if getattr(args, flag):
                connectors += ["--" + flag, getattr(args, flag).resolve()]
        call(*connectors, cwd=root)
    destination = (
        args.out or ROOT / "runs" / ("followup" if args.followup else args.name)
    ).resolve()
    if args.prepare_only:
        print("Verified dependencies and pinned sources for", args.name)
        return
    controller = ROOT if args.current_controller else root
    for flag in ("--agent", "--evaluator"):
        if flag in extra:
            pos = extra.index(flag) + 1
            extra[pos] = root / extra[pos]
    if args.name == "packing":
        pilot = destination.with_name(destination.name + "-pilot")
        call(
            py,
            "-B",
            "-m",
            "arx",
            "calibrate",
            root / "examples/packing/plan.json",
            "--repo",
            root,
            "--seed",
            80201,
            "--out",
            pilot,
            "--evaluator",
            root / "examples/packing/evaluate.py",
            cwd=controller,
        )
        extra.extend(["--prior", pilot])
    if args.freeze_only:
        extra.append("--freeze-only")
    call(
        py,
        "-B",
        "-u",
        "-m",
        "arx",
        "run",
        root / f"examples/{example}/plan.json",
        "--repo",
        root,
        "--revision",
        revision,
        "--out",
        destination,
        "--seed",
        seed,
        "--repeats",
        repeats,
        "--policies",
        *policies,
        *extra,
        cwd=controller,
    )
    if not args.freeze_only:
        call(py, "-B", "-m", "arx", "replay", destination, cwd=ROOT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=PANELS)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--current-python", action="store_true", help="use an existing pinned runtime"
    )
    parser.add_argument(
        "--current-controller",
        action="store_true",
        help="new launch with the current controller and original inputs",
    )
    parser.add_argument(
        "--followup", action="store_true", help="separate byte comparison at seed 41322"
    )
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--factor", type=Path)
    parser.add_argument("--repair", type=Path)
    reproduce(parser.parse_args())
