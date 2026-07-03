"""Narratia (v2 section 44) -- proposes, the deterministic engine disposes.

Every proposal passes the deterministic validation gate (`validate_proposal`)
before it can touch a cycle: parse, normalize its attribution to narratia,
dedupe against known canonical forms, and check for contradictions against
the governing contract. A proposal that fails any step is described as "an
invalid proposal" or "a bad handler" -- never any other way -- and the
rejection is recorded rather than silently dropped.

Admitted handlers are applied as `inherited when ... from narratia` blocks,
in memory only -- this layer never writes to disk. The caller commits.

The gate itself is pure and deterministic: no LLM, no network, no clock.
`NarratiaReference` is the reference `complete`-callable implementation of
the `Narratia` protocol; it is the only place in this module an LLM call
(or any nondeterminism) can occur.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from liminate import LiminateResult, ResultStatus, leading_indent, parse_when_block, render, reorder, run, tokenize

from .acquisition import failure_discriminator


class Narratia(Protocol):
    def generalize(
        self,
        failures: list[dict],
        contract: str,
        inherited_handlers: list[str],
    ) -> list[str]: ...


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    lines = stripped.split("\n")
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _split_header_and_actions(proposal: str) -> tuple[str | None, list[str]]:
    lines = _strip_fences(proposal).split("\n")
    header, header_idx = None, None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        header, header_idx = line, i
        break
    if header is None:
        return None, []
    action_lines = [line for line in lines[header_idx + 1 :] if line.strip()]
    return header, action_lines


def flatten_action_lines(handler_text: str) -> list[str]:
    lines = handler_text.split("\n")
    return [line.strip() for line in lines[1:] if line.strip()]


def extract_deontic_lines(contract: str) -> list[str]:
    """Top-level (indent-0) `require`/`forbid` lines only -- the same
    surface the D-4 pre-pass itself reads (v2 section 44 pin N2)."""
    lines = []
    for line in contract.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if leading_indent(line) != 0:
            continue
        toks = tokenize(line)
        if not toks or toks[0].type.name != "VERB" or toks[0].value not in ("require", "forbid"):
            continue
        lines.append(stripped)
    return lines


def _pre_pass_warnings(lines: list[str]) -> list[str]:
    if not lines:
        return []
    result = run("\n".join(lines), auto_confirm_amber=True, enter_phase2=False)
    for r in result.results:
        if r.status is ResultStatus.SUCCESS and r.executed is False and r.output:
            return list(r.output)
    return []


@dataclass
class GateDecision:
    admitted: bool
    canonical: str | None  # attributed canonical form when admitted
    error: str | None  # gate error text when rejected


def validate_proposal(
    proposal: str,
    contract_deontic_lines: list[str],
    admitted_action_lines: list[str],
    known_canonicals: set[str],
    composition_names: set[str],
) -> GateDecision:
    # 1. Structure
    header, action_lines = _split_header_and_actions(proposal)
    if header is None or not action_lines:
        return GateDecision(False, None, "a proposal with no action lines is invalid")

    # 2. Parse
    header_tokens = reorder(tokenize(header))
    if isinstance(header_tokens, LiminateResult):
        return GateDecision(False, None, header_tokens.message)

    action_token_lists = []
    for line in action_lines:
        toks = reorder(tokenize(line))
        if isinstance(toks, LiminateResult):
            return GateDecision(False, None, toks.message)
        action_token_lists.append(toks)

    node = parse_when_block(header_tokens, action_token_lists, composition_names)
    if isinstance(node, LiminateResult):
        # ERROR_PARSE (grammar, out-of-vocabulary verbs) or AMBER_PRECEDENCE
        # (mixed and/or -- a governance rule may not be ambiguous, N8).
        return GateDecision(False, None, node.message)

    # 3. Normalize (N1) -- authorship cannot be spoofed.
    node.inherited = True
    node.inherited_from = "narratia"
    canonical = render(node)

    # 4. Dedupe (N4)
    if canonical in known_canonicals:
        return GateDecision(False, None, "duplicate of an existing rule")

    # 5. Contradiction (N2) -- differential and flattened, public surface only.
    candidate_action_lines = flatten_action_lines(canonical)
    baseline_lines = contract_deontic_lines + admitted_action_lines
    candidate_lines = baseline_lines + candidate_action_lines

    baseline_warnings = set(_pre_pass_warnings(baseline_lines))
    candidate_warnings = set(_pre_pass_warnings(candidate_lines))
    new_warnings = candidate_warnings - baseline_warnings
    if new_warnings:
        return GateDecision(False, None, " ".join(sorted(new_warnings)))

    return GateDecision(True, canonical, None)


_FAILURE_ADDITIVE_KEYS = frozenset({"claim", "line", "status", "message", "failure_type"})


def _render_failure(envelope: dict) -> list[str]:
    lines = [
        f"- claim: {envelope.get('claim')}",
        f"  discriminator: {failure_discriminator(envelope)}",
        f"  message: {envelope.get('message')}",
    ]
    for key in sorted(envelope.keys() - _FAILURE_ADDITIVE_KEYS):
        lines.append(f"  {key}: {envelope[key]}")
    return lines


def _build_prompt(failures: list[dict], contract: str, inherited_handlers: list[str]) -> str:
    lines = [
        "You are Narratia. Propose governance rules that generalize the",
        "failure pattern below rather than patching this one instance.",
        "",
        "Governing contract:",
        contract,
        "",
        "Cycle failures:",
    ]
    for envelope in failures:
        lines.extend(_render_failure(envelope))
    lines.append("")
    lines.append("Existing handlers (dedupe targets -- do not repeat these):")
    lines.extend(inherited_handlers if inherited_handlers else ["(none)"])
    lines.append("")
    lines.append(
        "Return only plain `when` handler blocks in bounded Liminate: a "
        "header line followed by indented action lines, one block per "
        "generalized rule, each block separated from the next by a blank "
        "line. Do not repeat a dedupe target. Do not include commentary."
    )
    return "\n".join(lines)


def _split_completion_into_blocks(text: str) -> list[str]:
    stripped = _strip_fences(text)
    blocks: list[str] = []
    current: list[str] = []
    for line in stripped.split("\n"):
        if line.strip():
            current.append(line)
        elif current:
            blocks.append(_strip_fences("\n".join(current)))
            current = []
    if current:
        blocks.append(_strip_fences("\n".join(current)))
    return [b for b in blocks if b]


class NarratiaReference:
    """Reference implementation of the `Narratia` protocol.

    Takes an injected `complete: Callable[[str], str]` -- any completion
    client wrapped in a lambda. Zero LLM SDK dependency here or anywhere
    in this layer; this class knows nothing about any particular
    provider, only that it can call `complete(prompt) -> str` once per
    `generalize` call.
    """

    def __init__(self, complete: Callable[[str], str]) -> None:
        self._complete = complete

    def generalize(
        self,
        failures: list[dict],
        contract: str,
        inherited_handlers: list[str],
    ) -> list[str]:
        prompt = _build_prompt(failures, contract, inherited_handlers)
        response = self._complete(prompt)
        return _split_completion_into_blocks(response)
