"""AutoResearch-X. Python entry points mirror the CLI."""

from .ablation import ablate
from .audit import replay, trace
from .bounds import refine_moves
from .calibration import History
from .calibration import fit as fit_exchange
from .campaign import replay_exchange, run_exchange
from .challenge import audit_weights, missed_fraction
from .confirmation import confirmation_queue
from .deferred import deferred_audit
from .exchange import Budget, Observation, race
from .funded import UniformAudit, find_one, run_funded
from .onboard import calibrate, create_plan, probe
from .pricing import price
from .proxy import follow_plan, proxy_plan
from .rescue import RescueDesign, audit_rejects
from .reserve import reserve_tests
from .restore import resume_exchange
from .sequential import SequentialAudit
from .study import run
from .tickets import next_action
from .verify import recompute, verify_recheck

__all__ = [
    "SequentialAudit",
    "UniformAudit",
    "run_funded",
    "find_one",
    "RescueDesign",
    "audit_rejects",
    "run_exchange",
    "resume_exchange",
    "replay_exchange",
    "audit_weights",
    "missed_fraction",
    "confirmation_queue",
    "reserve_tests",
    "proxy_plan",
    "follow_plan",
    "deferred_audit",
    "Budget",
    "History",
    "Observation",
    "fit_exchange",
    "next_action",
    "race",
    "ablate",
    "calibrate",
    "create_plan",
    "probe",
    "price",
    "run",
    "refine_moves",
    "replay",
    "trace",
    "recompute",
    "verify_recheck",
]
