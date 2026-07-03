"""Locked type surface for Invariant (v2 section 42).

Status vocabulary: "verified" | "corrected" | "escalated" | "pending".
`pending` is reserved for the prediction capability (deferred,
condition-gated re-check) -- outside the execution-only MVP this build
ships. This loop never assigns it.

Escalation reasons are locked verbatim:
  "claim will not converge"   -- stall: the same failure recurs across
                                  consecutive cycles.
  "ground will not stabilize" -- flaky: the stabilization layer cannot
                                  settle a claim into stable-pass or
                                  stable-fail within budget.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from liminate import ContractResult


@dataclass
class AgentTask:
    contract: str
    failures: list[dict]
    cycle: int


@dataclass
class AgentResponse:
    claims: dict[str, str]


@dataclass
class ClaimOutcome:
    name: str
    status: str
    escalation_reason: str | None
    cycles: int
    corrections: list[str] = field(default_factory=list)
    handler: str | None = None


@dataclass
class CycleReport:
    cycle: int
    samples: int
    probe_runs: int
    budget_remaining: int | None
    claim_states: dict[str, str]
    failures: list[dict]


@dataclass
class InvariantResult:
    claims: list[ClaimOutcome]
    total_cycles: int
    converged: bool
    inherited_handlers: list[str]
    new_handlers: list[str]
    final: ContractResult
