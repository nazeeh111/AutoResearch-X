"""AutoResearch-X. Python entry points mirror the CLI."""

from .ablation import ablate
from .audit import replay, trace
from .onboard import calibrate, create_plan, probe
from .pricing import price
from .study import run
from .verify import recompute, verify_recheck

__all__ = [
    "ablate",
    "calibrate",
    "create_plan",
    "probe",
    "price",
    "run",
    "replay",
    "trace",
    "recompute",
    "verify_recheck",
]
