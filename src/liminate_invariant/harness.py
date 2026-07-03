"""The Invariant cycle loop (v2 section 42).

run() never writes: no files, no network, no contract mutation beyond
the in-memory composed source built by acquisition.compose_source. The
harness proposes to the chain the same way the chain's contributors
propose to the harness; the caller commits.
"""

from __future__ import annotations

from typing import Callable

from .acquisition import _Budget, extract_inherited_handlers, identify_claims, stabilize_cycle
from .types import AgentResponse, AgentTask, ClaimOutcome, CycleReport, InvariantResult

_ENVELOPE_ADDITIVE_KEYS = frozenset({"claim", "line", "status", "message", "failure_type"})


def _failure_id(claim_name: str, envelope: dict) -> tuple:
    # REQUIREMENT_NOT_MET / PROHIBITION_VIOLATED metadata carries no
    # failure_type key (only PACK_VERB_FAILURE does) -- fall back to the
    # result status name, which is the finest-grained discriminator
    # core verbs have.
    failure_type = envelope.get("failure_type", envelope.get("status"))
    remaining = {k: v for k, v in envelope.items() if k not in _ENVELOPE_ADDITIVE_KEYS}
    return (claim_name, failure_type, repr(sorted(remaining.items())))


def _find_failure_envelope(failures: list[dict], claim_name: str) -> dict | None:
    for f in failures:
        if f.get("claim") == claim_name:
            return f
    return None


def run(
    contract: str,
    agent: Callable[[AgentTask], AgentResponse],
    *,
    probes: dict[str, Callable[[], str]] | None = None,
    domain_packs: list | None = None,
    max_cycles: int = 5,
    stabilization_k: int = 3,
    flaky_threshold: float = 0.34,
    acquisition_budget: int | None = None,
    narratia=None,
    on_cycle: Callable[[CycleReport], None] | None = None,
) -> InvariantResult:
    if narratia is not None:
        raise NotImplementedError("The Narratia layer ships in the next build.")

    domain_packs = list(domain_packs or [])
    claims = identify_claims(contract, domain_packs)
    inherited_handlers = extract_inherited_handlers(contract)
    budget = _Budget(acquisition_budget)

    status: dict[str, str | None] = {c: None for c in claims}
    escalation_reason: dict[str, str | None] = {c: None for c in claims}
    cycles_seen = {c: 0 for c in claims}
    corrections: dict[str, list[str]] = {c: [] for c in claims}
    ever_failed = {c: False for c in claims}
    fail_fid: dict[str, tuple | None] = {c: None for c in claims}
    fail_match_streak = {c: 0 for c in claims}
    flaky_streak = {c: 0 for c in claims}

    final_result = None
    cycle = 0
    failures_for_agent: list[dict] = []
    non_claim_error_hit = False
    cycle_samples = None

    while True:
        cycle += 1
        task = AgentTask(contract=contract, failures=failures_for_agent, cycle=cycle)
        response = agent(task)

        cycle_samples = stabilize_cycle(
            contract=contract,
            values_base=dict(response.claims),
            probes=probes,
            claims=claims,
            domain_packs=domain_packs,
            k=stabilization_k,
            flaky_threshold=flaky_threshold,
            budget=budget,
        )

        if cycle_samples.final is not None:
            final_result = cycle_samples.final

        for c in claims:
            if status[c] is not None:
                continue
            cycles_seen[c] = cycle
            state = cycle_samples.claim_states[c]

            if state == "stable-pass":
                flaky_streak[c] = 0
                fail_fid[c] = None
                fail_match_streak[c] = 0
                status[c] = "corrected" if ever_failed[c] else "verified"

            elif state == "stable-fail":
                flaky_streak[c] = 0
                ever_failed[c] = True
                envelope = _find_failure_envelope(cycle_samples.failures, c)
                fid = _failure_id(c, envelope) if envelope else None
                if fail_fid[c] is not None and fail_fid[c] == fid:
                    fail_match_streak[c] += 1
                else:
                    fail_match_streak[c] = 0
                fail_fid[c] = fid
                if fail_match_streak[c] >= 2:
                    status[c] = "escalated"
                    escalation_reason[c] = "claim will not converge"
                else:
                    corrections[c].append(f"cycle {cycle}: re-elicited claims from agent")

            else:  # flaky
                ever_failed[c] = True
                fail_fid[c] = None
                fail_match_streak[c] = 0
                flaky_streak[c] += 1
                if flaky_streak[c] >= 2:
                    status[c] = "escalated"
                    escalation_reason[c] = "ground will not stabilize"
                else:
                    corrections[c].append(
                        f"cycle {cycle}: re-acquired grounds (K={stabilization_k})"
                    )

        if on_cycle is not None:
            on_cycle(CycleReport(
                cycle=cycle,
                samples=cycle_samples.samples,
                probe_runs=cycle_samples.probe_runs,
                budget_remaining=budget.remaining,
                claim_states=dict(cycle_samples.claim_states),
                failures=list(cycle_samples.failures),
            ))

        if cycle_samples.non_claim_error:
            non_claim_error_hit = True
            break

        failures_for_agent = cycle_samples.failures

        if all(status[c] is not None for c in claims):
            break
        if cycle >= max_cycles:
            break

    for c in claims:
        if status[c] is None:
            last_state = cycle_samples.claim_states[c]
            status[c] = "escalated"
            escalation_reason[c] = (
                "ground will not stabilize" if last_state == "flaky" else "claim will not converge"
            )

    claim_outcomes = [
        ClaimOutcome(
            name=c,
            status=status[c],
            escalation_reason=escalation_reason[c],
            cycles=cycles_seen[c],
            corrections=corrections[c],
            handler=None,
        )
        for c in claims
    ]

    converged = (
        not non_claim_error_hit
        and all(o.status in ("verified", "corrected") for o in claim_outcomes)
    )

    return InvariantResult(
        claims=claim_outcomes,
        total_cycles=cycle,
        converged=converged,
        inherited_handlers=inherited_handlers,
        new_handlers=[],
        final=final_result,
    )
