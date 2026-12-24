#!/bin/sh
# Called by ./reproduce from the repository root.
set -eu
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
python=${PYTHON:-python3}
command=${1:-check}
case "$command" in
    check|freeze)
        if [ "$command" = check ]; then
            set -- -m study.decoder_artifacts
        else
            set -- -m study.decoders freeze
        fi
        if "$python" -B -c 'import numpy' 2>/dev/null; then
            exec "$python" -B "$@"
        elif command -v uv >/dev/null; then
            exec uv run --no-project --isolated --python 3.12.13 --with numpy==2.5.5 python -B "$@"
        else
            echo "Provide Python with NumPy or install uv to replay the decoder logs." >&2
            exit 2
        fi
        ;;
    --full|--search|--confirm|--rtl|--rescore) ;;
    *) echo "Usage: ./reproduce decoders [check|freeze|--search|--confirm|--full|--rescore|--rtl]" >&2; exit 2 ;;
esac
if "$python" -B -c '
from importlib.metadata import version
from pathlib import Path
import platform
if platform.python_version() != Path(".python-version").read_text().strip():
    raise SystemExit(1)
for line in Path("requirements-macos.txt").read_text().splitlines():
    if line and not line.startswith("#"):
        name, pin = line.split("==")
        # YAML and dacite are used only by the older OpenEvolve comparison.
        if name not in ("PyYAML", "dacite") and version(name) != pin:
            raise SystemExit(1)
' 2>/dev/null; then
    trainer() { "$python" -B "$@"; }
elif command -v uv >/dev/null; then
    trainer() { uv run --no-project --isolated --python 3.12.13 --with-requirements requirements-macos.txt python -B "$@"; }
else
    echo "Provide uv or the pinned Python 3.12.13 training environment." >&2
    exit 2
fi
case "$command" in
    --rescore) trainer scripts/prepare.py text; trainer -m study.decoder_artifacts --rescore; exit ;;
    --rtl) trainer -m study.decoder_artifacts --rtl; exit ;;
esac
if [ "$1" != --confirm ]; then
    trainer scripts/prepare.py text
    trainer -m study.decoders search
    trainer -m study.decoder_check replay
fi
if [ "$1" != --search ]; then
    trainer -m study.decoder_check targets
    trainer -m study.decoders confirm
fi
