"""Invariant by Liminate -- a deterministic claim-verification
correction harness for AI agents, built on liminate.run().

    import liminate_invariant as invariant
"""

from .harness import run
from .narratia import Narratia, NarratiaReference
from .simple import simple
from .types import AgentResponse, AgentTask, ClaimOutcome, CycleReport, InvariantResult

__all__ = [
    "run",
    "simple",
    "Narratia",
    "NarratiaReference",
    "AgentTask",
    "AgentResponse",
    "ClaimOutcome",
    "CycleReport",
    "InvariantResult",
]
