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


def identify_claims(contract: str, domain_packs: list) -> list[str]:
    domain_packs = list(domain_packs or [])
    # Constructing a Session activates the packs' verb vocabulary as
    # process-global state (liminate.Session.__init__), which is what
    # lets tokenize() below recognize a pack-supplied verb word as a
    # VERB token instead of UNKNOWN.
    Session(domain_packs=domain_packs)
    pack_verbs = {sig.word for pack in domain_packs for sig in pack.verbs()}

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
