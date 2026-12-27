#!/bin/sh
# Called by ./reproduce from the repository root.
set -eu
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONHASHSEED=0
python=${PYTHON:-python3}
case "$*" in
    *--train*|--rescue*|--rare*|--workers*|--audit*|--compare*|--full|--refill|--refill-search|--refill-confirm|--refill-long|--refit|--prepare|--search|--confirm|--verify) ;;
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

run_search() {
    if [ ! -f work/v2/run/freeze.json ]; then
        exchange_python -m study.experiment search
    fi
    exchange_python -m study.gate search
}

run_confirmations() {
    if [ ! -f work/v2/run/complete.json ]; then
        exchange_python -m study.gate primary
    fi
    exchange_python -m study.statistics --local
    exchange_python -m study.option score
    exchange_python -m study.census confirm
    exchange_python -m study.tables --local
    exchange_python -m study.clock_budget --local
}

run_refill() {
    exchange_python -m study.refill_runs search
    exchange_python -m study.refill_runs confirm
    exchange_python -m study.refill_runs long
    exchange_python -m study.reservations --local
}

run_rare() {
    echo 'Work to first hit is minimized. Use the direction-aware task counts in the final summary.'
    case "$*" in
        --train)
            exchange_python -m study.rare screen
            exchange_python -m study.rare exam
            exchange_python -m study.rare compare
            ;;
        ""|--verify) exchange_python -m study.rare verify ;;
        *) echo "Usage: ./reproduce rare [--train | --verify]" >&2; exit 2 ;;
    esac
    exchange_python -m study.rescue_report --rare
}

case "$1" in
    --full)
        if [ ! -f work/v2/run/freeze.json ]; then
            exchange_python -m study.experiment prepare
        fi
        run_search
        run_confirmations
        run_refill
        ;;
    --workers)
        shift
        exchange_python -m study.throughput "$@"
        ;;
    --rare)
        shift
        run_rare "$@"
        if [ "$*" = --train ]; then
            exchange_python -m study.rescue_costs --local work/v3 --panel rare
        fi
        ;;
    --rescue)
        shift
        if [ "$*" = --refit ]; then
            exchange_python -m study.rescue_example
            exit 0
        fi
        echo 'Frozen bootstrap logs count positive differences. For work to target, use the corrected table below.'
        case "$*" in
            --train)
                exchange_python -m study.rescue_study screen
                exchange_python -m study.rescue_study exam
                exchange_python -m study.rescue_study compare
                exchange_python -m study.rescue_archives regenerate
                ;;
            --verify)
                exchange_python -m study.rescue_study verify
                exchange_python -m study.rescue_archives verify
                ;;
            *) echo "Usage: ./reproduce rescue [--train | --verify]" >&2; exit 2 ;;
        esac
        exchange_python -m study.rescue_diagnostics
        exchange_python -m study.rescue_report
        run_rare "$@"
        if [ "$*" = --train ]; then
            exchange_python -m study.rescue_costs --local work/v3
            exchange_python -m study.throughput --train
        else
            exchange_python -m study.rescue_costs
            exchange_python -m study.throughput
        fi
        exchange_python -m study.funded
        exchange_python -m study.rescue_sensitivity
        exchange_python -m study.rescue_trace
        ;;
    --audit)
        shift
        if [ "$#" = 0 ]; then set -- verify; fi
        exchange_python -m study.boundary_runs "$@"
        ;;
    --compare) shift; exchange_python -m study.repeat "$@" ;;
    --proof) shift; exchange_python -m study.showcase "$@" ;;
    --refill-search) exchange_python -m study.refill_runs search ;;
    --refill-confirm) exchange_python -m study.refill_runs confirm ;;
    --refill-long)
        exchange_python -m study.refill_runs long
        exchange_python -m study.reservations --local
        ;;
    --refit) exchange_python -m study.refill_runs refit ;;
    --refill) run_refill ;;
    --prepare) exchange_python -m study.experiment prepare ;;
    --search) run_search ;;
    --confirm) run_confirmations ;;
    --verify)
        exchange_python -m study.check --all
        exchange_python -m study.gate verify
        exchange_python -m study.census verify
        exchange_python -m study.tables --verify
        exchange_python -m study.clock_budget
        exchange_python -m study.refill_runs verify
        exchange_python -m study.reservations
        ;;
    *) exchange_python -m study.check "$@" ;;
esac
