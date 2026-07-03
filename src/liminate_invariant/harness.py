"""The Invariant cycle loop (v2 section 42).

run() never writes: no files, no network, no contract mutation beyond
the in-memory composed source built by acquisition.compose_source. The
harness proposes to the chain the same way the chain's contributors
propose to the harness; the caller commits.
"""

from __future__ import annotations

from typing import Callable

from .acquisition import (
    _Budget,
    extract_inherited_handlers,
    failure_discriminator,
    identify_claims,
    pack_verb_names,
    stabilize_cycle,
)
from .narratia import extract_deontic_lines, flatten_action_lines, validate_proposal
from .types import AgentResponse, AgentTask, ClaimOutcome, CycleReport, InvariantResult

_ENVELOPE_ADDITIVE_KEYS = frozenset({"claim", "line", "status", "message", "failure_type"})


def _failure_id(claim_name: str, envelope: dict) -> tuple:
    remaining = {k: v for k, v in envelope.items() if k not in _ENVELOPE_ADDITIVE_KEYS}
    return (claim_name, failure_discriminator(envelope), repr(sorted(remaining.items())))


def _run_narratia_round(
    narratia,
    cycle: int,
    working_contract: str,
    failures: list[dict],
    inherited_handlers: list[str],
    new_handlers: list[str],
    composition_names: set[str],
) -> tuple[list[str], list[str]]:
    """One Narratia round for this cycle (v2 section 44). Does not mutate
    any of its arguments. Returns `(admitted_canonicals, corrections)` in
    generation order -- both empty when nothing was proposed or every
    proposal was rejected/over budget.
    """
    cap = len({failure_discriminator(f) for f in failures})
    known_canonicals = set(inherited_handlers) | set(new_handlers)
    admitted_action_lines = [
        line for h in inherited_handlers + new_handlers for line in flatten_action_lines(h)
    ]
    contract_deontic_lines = extract_deontic_lines(working_contract)

    admitted: list[str] = []
    corrections: list[str] = []

    def _gate_and_record(proposal: str) -> dict | None:
        if len(admitted) >= cap:
            corrections.append(
                f"cycle {cycle}: an invalid proposal was rejected (over budget this cycle)"
            )
            return None
        decision = validate_proposal(
            proposal, contract_deontic_lines, admitted_action_lines, known_canonicals, composition_names,
        )
        if decision.admitted:
            admitted.append(decision.canonical)
            known_canonicals.add(decision.canonical)
            admitted_action_lines.extend(flatten_action_lines(decision.canonical))
            header_line = decision.canonical.split("\n")[0]
            corrections.append(f"cycle {cycle}: handler admitted: {header_line}")
            return None
        first_line = decision.error.split("\n")[0]
        corrections.append(f"cycle {cycle}: an invalid proposal was rejected ({first_line})")
        return {"claim": None, "status": "PROPOSAL_REJECTED", "message": decision.error, "proposal": proposal}

    known_handlers = inherited_handlers + new_handlers
    proposals = narratia.generalize(failures, working_contract, known_handlers)
    rejections = [r for r in (_gate_and_record(p) for p in proposals) if r is not None]

    if rejections:
        retry_proposals = narratia.generalize(failures + rejections, working_contract, known_handlers)
        for p in retry_proposals:
            _gate_and_record(p)

    return admitted, corrections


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
    domain_packs = list(domain_packs or [])
    claims = identify_claims(contract, domain_packs)
    inherited_handlers = extract_inherited_handlers(contract)
    composition_names = pack_verb_names(domain_packs)
    budget = _Budget(acquisition_budget)

    status: dict[str, str | None] = {c: None for c in claims}
    escalation_reason: dict[str, str | None] = {c: None for c in claims}
    cycles_seen = {c: 0 for c in claims}
    corrections: dict[str, list[str]] = {c: [] for c in claims}
    claim_handler: dict[str, str | None] = {c: None for c in claims}
    ever_failed = {c: False for c in claims}
    fail_fid: dict[str, tuple | None] = {c: None for c in claims}
    fail_match_streak = {c: 0 for c in claims}
    flaky_streak = {c: 0 for c in claims}

    final_result = None
    cycle = 0
    failures_for_agent: list[dict] = []
    non_claim_error_hit = False
    cycle_samples = None
    working_contract = contract
    new_handlers: list[str] = []

    while True:
        cycle += 1
        task = AgentTask(contract=working_contract, failures=failures_for_agent, cycle=cycle)
        response = agent(task)

        cycle_samples = stabilize_cycle(
            contract=working_contract,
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

        # Narratia round (N9): only when another cycle will actually run
        # the admitted handler through in-loop discipline.
        unresolved_remain = any(status[c] is None for c in claims)
        if narratia is not None and cycle_samples.failures and unresolved_remain and cycle < max_cycles:
            admitted, round_corrections = _run_narratia_round(
                narratia=narratia,
                cycle=cycle,
                working_contract=working_contract,
                failures=cycle_samples.failures,
                inherited_handlers=inherited_handlers,
                new_handlers=new_handlers,
                composition_names=composition_names,
            )
            if round_corrections or admitted:
                failing_claims = [c for c in claims if cycle_samples.claim_states[c] == "stable-fail"]
                for c in failing_claims:
                    corrections[c].extend(round_corrections)
                if admitted:
                    new_handlers.extend(admitted)
                    working_contract = (
                        contract.rstrip("\n") + "\n\n" + "\n\n".join(new_handlers) + "\n"
                    )
                    for c in failing_claims:
                        claim_handler[c] = admitted[-1]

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
            handler=claim_handler[c],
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
        new_handlers=new_handlers,
        final=final_result,
    )
