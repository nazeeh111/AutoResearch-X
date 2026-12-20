#!/bin/sh
# Called by ./reproduce from the repository root.
set -eu
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONHASHSEED=0
python=${PYTHON:-python3}
case "$*" in
    *--train*|--full|--prepare|--search|--confirm) ;;
    *) exec "$python" -B -m study.check "$@" ;;
esac

# Prefer an already matching environment. uv resolves all pinned dependencies
# when the active interpreter does not have them.
if "$python" -B -c '
import sys
from pathlib import Path
from importlib.metadata import version
if sys.version.split()[0] != Path(".python-version").read_text().strip():
    sys.exit(1)
for row in Path("requirements-exchange.txt").read_text().splitlines():
    if row and not row.startswith("#"):
        name, pin = row.split("==")
        if version(name) != pin:
            sys.exit(1)
' 2>/dev/null; then
    runner=local
elif command -v uv >/dev/null; then
    runner=uv
else
    echo "Install uv or provide Python 3.12.13 with requirements-exchange.txt via PYTHON." >&2
    exit 2
fi

exchange_python() {
    if [ "$runner" = local ]; then
        "$python" -B "$@"
    else
        uv run --no-project --isolated --python 3.12.13 --with-requirements requirements-exchange.txt python -B "$@"
    fi
}

case "$1" in
    --full)
        for phase in prepare search confirm; do
            exchange_python -m study.experiment "$phase"
        done
        exchange_python -m study.statistics --local
        ;;
    --prepare|--search|--confirm)
        exchange_python -m study.experiment "${1#--}" ;;
    *) exchange_python -m study.check "$@" ;;
esac
