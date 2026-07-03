"""Acquisition + stabilization (Addendum v1c).

Owns every direct call to liminate.run(): source composition, claim and
inherited-handler extraction, and the K-sample stabilization layer that
turns noisy ground into stable-pass / stable-fail / flaky per claim,
per cycle. harness.py never calls liminate.run() itself -- it only ever
sees this module's stabilized output.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from liminate import ContractResult, Session, leading_indent, reorder, run, tokenize


def _sanitize(value: str) -> str:
    return value.replace('"', "'").replace("\n", " ")


def compose_source(contract: str, values: dict[str, str]) -> str:
    for name in values:
        if any(ch.isspace() for ch in name) or '"' in name:
            raise ValueError(f"invalid source name: {name!r}")

    injected = [
        f'remember a source called {name} with "{_sanitize(value)}"'
        for name, value in values.items()
    ]
    if not injected:
        return contract

    lines = contract.split("\n")
    insertion_idx = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if stripped.startswith("about"):
            insertion_idx = i + 1
        break

    new_lines = lines[:insertion_idx] + injected + lines[insertion_idx:]
    return "\n".join(new_lines)


def pack_verb_names(domain_packs: list) -> set[str]:
    return {sig.word for pack in domain_packs for sig in pack.verbs()}


def failure_discriminator(envelope: dict) -> str:
    # REQUIREMENT_NOT_MET / PROHIBITION_VIOLATED metadata carries no
    # failure_type key (only PACK_VERB_FAILURE does) -- fall back to the
    # result status name, which is the finest-grained discriminator
    # core verbs have.
    return envelope.get("failure_type", envelope.get("status"))


def identify_claims(contract: str, domain_packs: list) -> list[str]:
    domain_packs = list(domain_packs or [])
    # Constructing a Session activates the packs' verb vocabulary as
    # process-global state (liminate.Session.__init__), which is what
    # lets tokenize() below recognize a pack-supplied verb word as a
    # VERB token instead of UNKNOWN.
    Session(domain_packs=domain_packs)
    pack_verbs = pack_verb_names(domain_packs)

    claims = []
    for line in contract.split("\n"):
        if leading_indent(line) != 0:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        tokens = reorder(tokenize(line))
        if not isinstance(tokens, list):
            continue
        verb_token = next((t for t in tokens if t.type.name == "VERB"), None)
        if verb_token is None:
            continue
        if verb_token.value in ("require", "forbid") or verb_token.value in pack_verbs:
            claims.append(stripped)
    return claims


FAILURE_STATUSES = frozenset({"PACK_VERB_FAILURE", "REQUIREMENT_NOT_MET", "PROHIBITION_VIOLATED"})
NON_CLAIM_ERROR_STATUSES = frozenset({"ERROR_PARSE", "ERROR_SEMANTIC", "ERROR_RUNTIME"})


class _Budget:
    """Mutable acquisition-budget tracker. None-limit is unbounded."""

    def __init__(self, limit: int | None) -> None:
        self.remaining = limit

    def can_afford(self, n: int) -> bool:
        return self.remaining is None or self.remaining >= n

    def spend(self, n: int) -> None:
        if self.remaining is not None:
            self.remaining -= n


@dataclass
class CycleSamples:
    claim_states: dict[str, str]
    failures: list[dict]
    final: ContractResult | None
    samples: int
    probe_runs: int
    non_claim_error: bool


def _evaluate_sample(result: ContractResult, claims: list[str]):
    claims_set = set(claims)
    per_claim_pass = {c: True for c in claims}
    failures: list[dict] = []
    non_claim_error = False
    for r in result.results:
        status_name = r.status.name
        source = r.source.strip() if r.source is not None else None
        if source in claims_set:
            if status_name in FAILURE_STATUSES:
                per_claim_pass[source] = False
                envelope = dict(r.metadata or {})
                envelope.update({
                    "claim": source,
                    "line": r.line,
                    "status": status_name,
                    "message": r.message,
                })
                failures.append(envelope)
        elif status_name in NON_CLAIM_ERROR_STATUSES:
            non_claim_error = True
    return per_claim_pass, failures, non_claim_error


def _run_sample(contract: str, values: dict[str, str], claims: list[str], domain_packs: list):
    source = compose_source(contract, values)
    result = run(source, domain_packs=domain_packs, auto_confirm_amber=True, enter_phase2=False)
    per_claim_pass, failures, non_claim_error = _evaluate_sample(result, claims)
    return result, per_claim_pass, failures, non_claim_error


def stabilize_cycle(
    contract: str,
    values_base: dict[str, str],
    probes: dict[str, Callable[[], str]] | None,
    claims: list[str],
    domain_packs: list,
    k: int,
    flaky_threshold: float,
    budget: "_Budget",
) -> CycleSamples:
    """K-sample stabilization (P6). Aggregation is asymmetric by
    design: a fail verdict is never asserted on mixed evidence
    (v1c section 36's sign-reversal argument) -- only a unanimous
    fail across every sample taken counts as stable-fail.
    """
    domain_packs = list(domain_packs or [])

    if not probes:
        result, per_claim_pass, failures, non_claim_error = _run_sample(
            contract, values_base, claims, domain_packs,
        )
        claim_states = {c: ("stable-pass" if per_claim_pass[c] else "stable-fail") for c in claims}
        return CycleSamples(claim_states, failures, result, 1, 0, non_claim_error)

    pass_counts = {c: 0 for c in claims}
    fail_counts = {c: 0 for c in claims}
    last_failures: list[dict] = []
    last_result = None
    samples_taken = probe_runs = 0
    non_claim_error = False

    for _ in range(k):
        if not budget.can_afford(len(probes)):
            break
        values = dict(values_base)
        for name, probe in probes.items():
            values[name] = probe()  # P3: probe overrides claim on collision
            budget.spend(1)
            probe_runs += 1
        result, per_claim_pass, failures, sample_error = _run_sample(
            contract, values, claims, domain_packs,
        )
        for c in claims:
            (pass_counts if per_claim_pass[c] else fail_counts)[c] += 1
        last_failures, last_result = failures, result
        samples_taken += 1
        non_claim_error = non_claim_error or sample_error
        if sample_error:
            break

    if samples_taken == 0:
        # Budget didn't cover even one full probe sweep this cycle. We
        # could not stabilize -- flaky is the honest outcome. Still run
        # one unbudgeted, probe-free execution purely so CycleSamples.final
        # stays populated for observability; its pass/fail verdicts are
        # discarded in favor of "flaky".
        result, _, failures, non_claim_error = _run_sample(
            contract, values_base, claims, domain_packs,
        )
        return CycleSamples({c: "flaky" for c in claims}, failures, result, 0, 0, non_claim_error)

    claim_states = {}
    for c in claims:
        total = pass_counts[c] + fail_counts[c]
        if fail_counts[c] == total:
            claim_states[c] = "stable-fail"
        elif pass_counts[c] / total >= 1 - flaky_threshold:
            claim_states[c] = "stable-pass"
        else:
            claim_states[c] = "flaky"

    return CycleSamples(
        claim_states, last_failures, last_result, samples_taken, probe_runs, non_claim_error,
    )


def extract_inherited_handlers(contract: str) -> list[str]:
    lines = contract.split("\n")
    handlers = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if leading_indent(line) == 0 and stripped and not stripped.startswith("--"):
            tokens = tokenize(line)
            if (
                len(tokens) >= 2
                and tokens[0].type.name == "OPERATOR" and tokens[0].value == "inherited"
                and tokens[1].type.name == "CONNECTIVE" and tokens[1].value == "when"
            ):
                block = [line]
                j = i + 1
                while j < n and leading_indent(lines[j]) > 0:
                    block.append(lines[j])
                    j += 1
                handlers.append("\n".join(block))
                i = j
                continue
        i += 1
    return handlers
