"""Narratia protocol (v2 section 44) -- ships as a Protocol only in this
build; the validation gate, reference implementation, and anti-flooding
are build 3. Recorded here without being implemented:

1. Deterministic validation gate: every proposal is parsed and checked
   for contradictions against the existing contract before acceptance.
   A bad proposal from Narratia is described as "an invalid proposal"
   or "a bad handler" -- never any other way. One error-fed retry;
   rejections are recorded, never silently dropped.
2. In-memory application: accepted proposals are applied as
   `inherited when ... from narratia` handlers, in memory only -- this
   layer never writes to disk. The caller commits.
3. Budget and dedupe: one proposal per failure_type per run, with
   canonical-form deduplication so semantically identical proposals
   don't multiply.
"""

from __future__ import annotations

from typing import Protocol


class Narratia(Protocol):
    def generalize(
        self,
        failures: list[dict],
        contract: str,
        inherited_handlers: list[str],
    ) -> list[str]: ...
