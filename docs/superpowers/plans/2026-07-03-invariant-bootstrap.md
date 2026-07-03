# Invariant Bootstrap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Invariant harness core (`run()`, cycle loop, acquisition + stabilization, type surface, `simple()` adapter) — Narratia-less — per the `liminate-invariant` bootstrap build prompt (Invariant Checkpoint v2 §41/§42/§45 + Addenda v1a/v1c).

**Architecture:** Five modules (`types.py`, `acquisition.py`, `harness.py`, `simple.py`, `narratia.py`) behind a thin `__init__.py`. `acquisition.py` owns everything that touches `liminate.run()` directly (source composition, claim/handler extraction, K-sample stabilization); `harness.py` owns only the cycle loop and per-claim status bookkeeping over the *stabilized* signal acquisition hands it. `narratia.py` ships as a `Protocol` stub only.

**Tech Stack:** Python 3.11+, `liminate>=0.15.1,<0.16` (installed and verified: 0.15.1 is live on PyPI), pytest, hatchling build backend.

## Global Constraints

- Repo: `rmichaelthomas/liminate-invariant` (created, scaffold pushed to `main`, work happens on `feat/bootstrap-harness`).
- Package: PyPI dist `liminate-invariant`, import package `liminate_invariant`, alias idiom `import liminate_invariant as invariant`.
- Dependency: `liminate>=0.15.1,<0.16` — **verified**: PyPI serves 0.15.1, installed in `.venv`, `liminate.__all__` confirmed to include `run, ContractResult, LiminateResult, ResultStatus, DomainPack, tokenize, leading_indent, reorder, parse_when_block, render, Session, ...`.
- Public-surface-only: every `liminate` import goes through `liminate.__all__`. No `from liminate.xxx import ...` anywhere in `src/`.
- `run()` never writes: no file I/O, no network, anywhere in `src/`.
- Locked strings verbatim: statuses `verified`/`corrected`/`escalated`/`pending`; reasons `"claim will not converge"` / `"ground will not stabilize"`.
- Copy constraints (repo-wide, per Consistency Invariant 7): never write the banned failure-mode word the build prompt's section 7 prohibits (Narratia's failure mode is "an invalid proposal" or "a bad handler"). Avoid "interpreter" (say "liminate.run()" / "the deterministic Liminate engine"), "programming language" (say "prose-as-syntax language"), "snapshot", "register" (as our own product copy), "structural", "cluster", "analysis engine" — everywhere: code, comments, tests, README, PR text.
- Determinism: no network, no subprocess, no LLM, no clock dependence in the test suite.
- `pending` is vocabulary-only — never assigned by this loop's code paths.

---

## Verified Liminate grammar (ground truth, checked against the installed 0.15.1 wheel — the build prompt did not pin exact syntax)

```
liminate.run(source: str, *, domain_packs: list[DomainPack] | None = None,
             auto_confirm_amber: bool = False, enter_phase2: bool = True,
             on_result=None, on_blank=None) -> ContractResult
```

- `about <topic>` is optional, first-eligible-line only.
- Comments: lines starting with `--` are skipped by the runtime (mirrors `about`'s first-eligible-line skip rule).
- `remember a source called <name> with "<text>"` / `remember a number called <name> with <n>` — declares a value.
- `require <field> is <operator> <value>` / `forbid <field> is <operator> <value>` — condition grammar is identical between the two; `require` halts on false, `forbid` halts on true. Operators include `is equal to` (lexed as single token `equal_to`), `is above`, `is below`, `is not`. There is **no** `greater than` / `less than` — those are `above` / `below`.
- `REQUIREMENT_NOT_MET` metadata shape (verified, differs from the build prompt's generic description): `{"verb": "require", "condition": "<text>", "actual": "<text>"}` — **no `failure_type` key**. Same shape (`verb: "forbid"`) for `PROHIBITION_VIOLATED`.
- `PACK_VERB_FAILURE` metadata (from `interpreter.py`, e.g. the session-pack's `cite`/`verify`/`measure`/`fit`) **does** carry `failure_type` (e.g. `"substring_not_found"`, `"conformance_mismatch"`) plus verb-specific slots.
  → **Design decision:** `_failure_id` (harness.py) computes `failure_type` as `envelope.get("failure_type", envelope.get("status"))` — falls back to the status name for core verbs, which have no finer-grained failure_type. This is the one place the plan diverges from a literal reading of P5 to match observed reality; call this out in the PR description.
- `tokenize(line) -> list[Token]`; `Token.type` is an enum instance — compare via `.type.name == "VERB"` etc. **Never import `TokenType`** (it's not in `liminate.__all__` — would violate the no-submodule-import invariant). Reading `.type.name`/`.type.value` off tokens already returned by the public `tokenize`/`reorder` functions is not an import of the enum class, so it stays on the public surface.
- `reorder(tokens) -> list[Token] | LiminateResult` — canonicalizes token order to verb-first for well-formed lines; returns a `LiminateResult` (error) for malformed ones. `identify_claims` must check `isinstance(result, list)` before indexing.
- `leading_indent(line) -> int` — 0 for top-level and for blank lines; >0 for indented lines. Confirmed blank lines return 0, which means an indented-block collection loop can use `while leading_indent(lines[j]) > 0` and it naturally stops at a blank line without a separate blank check.
- `inherited when <condition> [unless <guard>] [from <agent>]` tokenizes as `OPERATOR(inherited)` then `CONNECTIVE(when)` first two tokens, confirmed with and without `from <agent>`.
- Pack verbs: `DomainPack.verbs() -> list[PackVerbSignature]`, each with a `.word` attribute (not part of the public surface as an importable type, but its `.word` attribute is readable off objects the pack itself returns — no import needed). Pack vocabulary is activated as **process-global state** by constructing `liminate.Session(domain_packs=domain_packs)` (confirmed in `run.py`: `Session.__init__` calls `deactivate_all_pack_words()` then `activate_pack_words(...)` for each pack). `identify_claims` must construct a throwaway `Session(domain_packs=domain_packs)` before tokenizing so pack verbs tokenize as `VERB` instead of `UNKNOWN`. `Session` is in `liminate.__all__`, so this stays on the public surface.

---

## File Structure

- `src/liminate_invariant/types.py` — the five locked dataclasses. No liminate imports except `ContractResult` (for the `InvariantResult.final` type annotation).
- `src/liminate_invariant/acquisition.py` — `compose_source`, `identify_claims`, `extract_inherited_handlers`, `stabilize_cycle`, plus the private `_Budget` and `CycleSamples` helper types. Owns every direct call to `liminate.run()`.
- `src/liminate_invariant/harness.py` — `run()` only. Imports `_Budget`/`stabilize_cycle`/`identify_claims`/`extract_inherited_handlers` from `acquisition.py`; never calls `liminate.run()` itself.
- `src/liminate_invariant/simple.py` — `simple(fn, *, source=)`.
- `src/liminate_invariant/narratia.py` — `Narratia` Protocol stub.
- `src/liminate_invariant/__init__.py` — re-exports `run, simple, Narratia` + the five types.
- `tests/test_types.py`, `tests/test_acquisition.py`, `tests/test_inherited_extraction.py`, `tests/test_harness.py`, `tests/test_simple.py` — one file per module, plus the dedicated inherited-handler extraction file the build prompt calls out separately.

---

## Task 1: `types.py` — the locked type surface

**Files:**
- Create: `src/liminate_invariant/types.py`
- Test: `tests/test_types.py`

**Interfaces:**
- Produces: `AgentTask(contract: str, failures: list[dict], cycle: int)`, `AgentResponse(claims: dict[str, str])`, `ClaimOutcome(name: str, status: str, escalation_reason: str | None, cycles: int, corrections: list[str] = [], handler: str | None = None)`, `CycleReport(cycle: int, samples: int, probe_runs: int, budget_remaining: int | None, claim_states: dict[str, str], failures: list[dict])`, `InvariantResult(claims: list[ClaimOutcome], total_cycles: int, converged: bool, inherited_handlers: list[str], new_handlers: list[str], final: ContractResult)`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_types.py
from liminate_invariant.types import (
    AgentTask, AgentResponse, ClaimOutcome, CycleReport, InvariantResult,
)


def test_agent_task_fields():
    t = AgentTask(contract="require x is equal to 1", failures=[], cycle=1)
    assert t.contract == "require x is equal to 1"
    assert t.failures == []
    assert t.cycle == 1


def test_agent_response_fields():
    r = AgentResponse(claims={"build-output": "green"})
    assert r.claims == {"build-output": "green"}


def test_claim_outcome_defaults():
    c = ClaimOutcome(name="require x is equal to 1", status="verified",
                      escalation_reason=None, cycles=1)
    assert c.corrections == []
    assert c.handler is None


def test_claim_outcome_locked_status_and_reason_strings():
    escalated = ClaimOutcome(
        name="require x is equal to 1", status="escalated",
        escalation_reason="claim will not converge", cycles=3,
    )
    assert escalated.status == "escalated"
    assert escalated.escalation_reason == "claim will not converge"
    flaky = ClaimOutcome(
        name="require y is equal to 2", status="escalated",
        escalation_reason="ground will not stabilize", cycles=2,
    )
    assert flaky.escalation_reason == "ground will not stabilize"


def test_cycle_report_fields():
    rep = CycleReport(cycle=1, samples=3, probe_runs=6, budget_remaining=94,
                       claim_states={"c1": "stable-pass"}, failures=[])
    assert rep.budget_remaining == 94


def test_invariant_result_new_handlers_always_empty_in_this_build():
    from liminate import ContractResult
    result = InvariantResult(
        claims=[], total_cycles=1, converged=True,
        inherited_handlers=[], new_handlers=[],
        final=ContractResult(results=[], symbol_table={}),
    )
    assert result.new_handlers == []


def test_status_vocabulary_documented():
    assert "pending" in ClaimOutcome.__doc__
    for word in ("verified", "corrected", "escalated"):
        assert word in ClaimOutcome.__doc__
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'liminate_invariant.types'`

- [ ] **Step 3: Write the implementation**

```python
# src/liminate_invariant/types.py
"""Locked type surface for Invariant (v2 section 42).

Status vocabulary: "verified" | "corrected" | "escalated" | "pending".
`pending` is reserved for the prediction capability (deferred,
condition-gated re-check) — outside the execution-only MVP this build
ships. This loop never assigns it.

Escalation reasons are locked verbatim:
  "claim will not converge"   -- stall: the same failure_id recurs
                                  across consecutive cycles.
  "ground will not stabilize" -- flaky: stabilize_cycle cannot settle
                                  a claim into stable-pass or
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests/test_types.py -v`
Expected: PASS (7 tests) — note `test_status_vocabulary_documented` requires the docstring to literally contain the four status words and both reason strings; adjust the module docstring wording if it fails.

- [ ] **Step 5: Commit**

```bash
git add src/liminate_invariant/types.py tests/test_types.py
git commit -m "feat: add locked type surface (types.py)"
```

---

## Task 2: `acquisition.py` — source composition + claim/handler extraction

**Files:**
- Create: `src/liminate_invariant/acquisition.py`
- Test: `tests/test_acquisition.py`, `tests/test_inherited_extraction.py`

**Interfaces:**
- Consumes: nothing from earlier tasks (only `liminate.tokenize/reorder/leading_indent/Session`).
- Produces: `compose_source(contract: str, values: dict[str, str]) -> str`; `identify_claims(contract: str, domain_packs: list) -> list[str]`; `extract_inherited_handlers(contract: str) -> list[str]`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_acquisition.py (composition + claim identification portion)
import pytest
from liminate_invariant.acquisition import compose_source, identify_claims


def test_compose_source_injects_after_about_line():
    contract = 'about a build gate\n\nrequire x is equal to 1\n'
    composed = compose_source(contract, {"build-output": "green"})
    lines = composed.split("\n")
    assert lines[0] == "about a build gate"
    assert lines[1] == 'remember a source called build-output with "green"'


def test_compose_source_injects_at_top_when_no_about_line():
    contract = 'require x is equal to 1\n'
    composed = compose_source(contract, {"build-output": "green"})
    assert composed.startswith('remember a source called build-output with "green"')


def test_compose_source_sanitizes_quotes_and_newlines():
    composed = compose_source("require x is equal to 1", {"probe": 'said "hi"\nline2'})
    assert '\n' not in composed.split("remember")[1].split("\n")[0]
    assert "'hi'" in composed
    assert '"hi"' not in composed


def test_compose_source_rejects_bad_names():
    with pytest.raises(ValueError):
        compose_source("require x is equal to 1", {"bad name": "v"})
    with pytest.raises(ValueError):
        compose_source("require x is equal to 1", {'bad"name': "v"})


def test_compose_source_empty_values_returns_contract_unchanged():
    contract = "require x is equal to 1"
    assert compose_source(contract, {}) == contract


def test_identify_claims_finds_require_and_forbid_top_level_only():
    contract = (
        "about a gate\n\n"
        'remember a number called x with 1\n'
        "require x is equal to 1\n"
        "forbid x is above 5\n"
        "inherited when x is above 5\n"
        '  show "blocked"\n'
    )
    claims = identify_claims(contract, domain_packs=[])
    assert claims == ["require x is equal to 1", "forbid x is above 5"]


def test_identify_claims_ignores_indented_when_block_actions():
    contract = (
        "inherited when x is above 5\n"
        "  forbid x is above 5\n"  # indented -- must NOT be picked up
    )
    assert identify_claims(contract, domain_packs=[]) == []
```

```python
# tests/test_inherited_extraction.py
from liminate_invariant.acquisition import extract_inherited_handlers


def test_extracts_inherited_when_with_attribution():
    contract = (
        "about a gate\n\n"
        "inherited when a build fails from compliance-agent\n"
        '  show "blocked"\n'
        '  forbid x is above 5\n'
        "require x is equal to 1\n"
    )
    handlers = extract_inherited_handlers(contract)
    assert len(handlers) == 1
    assert handlers[0] == (
        "inherited when a build fails from compliance-agent\n"
        '  show "blocked"\n'
        '  forbid x is above 5'
    )


def test_extracts_inherited_when_without_attribution():
    contract = (
        "inherited when a build fails\n"
        '  show "blocked"\n'
    )
    handlers = extract_inherited_handlers(contract)
    assert handlers == ['inherited when a build fails\n  show "blocked"']


def test_no_inherited_handlers_returns_empty_list():
    assert extract_inherited_handlers("require x is equal to 1") == []
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/pytest tests/test_acquisition.py tests/test_inherited_extraction.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `compose_source`, `identify_claims`, `extract_inherited_handlers`**

```python
# src/liminate_invariant/acquisition.py (part 1 of 2 -- part 2 is stabilize_cycle, Task 2b)
"""Acquisition + stabilization (Addendum v1c). Owns every direct call to
liminate.run(): source composition, claim/handler extraction, and the
K-sample stabilization layer that turns noisy ground into
stable-pass / stable-fail / flaky per claim, per cycle.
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
    Session(domain_packs=domain_packs)  # activates pack verb vocabulary for tokenize()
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
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/pytest tests/test_acquisition.py tests/test_inherited_extraction.py -v`
Expected: the composition/claims/extraction tests PASS (stabilize_cycle tests come in Task 2b and will still fail with ImportError at this point — run with `-k "not stabilize"` if you added stabilize tests to the same file already; otherwise this passes clean).

- [ ] **Step 5: Commit**

```bash
git add src/liminate_invariant/acquisition.py tests/test_acquisition.py tests/test_inherited_extraction.py
git commit -m "feat: add source composition and claim/handler extraction"
```

---

## Task 2b: `acquisition.py` — `stabilize_cycle` and the budget tracker

**Interfaces:**
- Consumes: `compose_source`, `identify_claims` outputs (a `list[str]` of claim texts) from Task 2.
- Produces: `_Budget(limit: int | None)` with `.remaining` (public attr) and `.can_afford(n)`/`.spend(n)`; `CycleSamples(claim_states: dict[str,str], failures: list[dict], final: ContractResult | None, samples: int, probe_runs: int, non_claim_error: bool)`; `stabilize_cycle(contract, values_base, probes, claims, domain_packs, k, flaky_threshold, budget) -> CycleSamples`.

**Design (verified against the real grammar above):**
- `FAILURE_STATUSES = {"PACK_VERB_FAILURE", "REQUIREMENT_NOT_MET", "PROHIBITION_VIOLATED"}`; `NON_CLAIM_ERROR_STATUSES = {"ERROR_PARSE", "ERROR_SEMANTIC", "ERROR_RUNTIME"}`.
- `_evaluate_sample(result, claims)` walks `result.results`, matches each `LiminateResult.source` (stripped, matches `identify_claims`'s stripped storage) against the claim set. A claim's `LiminateResult.status.name` in `FAILURE_STATUSES` → fail (build a failure envelope = `dict(r.metadata or {})` merged with `{"claim", "line", "status", "message"}`); otherwise pass. A **non-claim** line whose status is in `NON_CLAIM_ERROR_STATUSES` sets `non_claim_error = True` (P8 — claim lines themselves are exempt from this check per the literal spec wording "on lines that are not claims").
- No-probes path: exactly one sample, aggregate is `stable-pass`/`stable-fail` directly from that sample's per-claim pass/fail (nothing to stabilize).
- Probe-backed path: up to `k` samples. Each sample re-invokes every probe once (`P3`: probe output overrides the matching claim key in the merged values dict), spends `len(probes)` budget units, composes, runs, evaluates. Stop sampling early (`budget.can_afford(len(probes))` is `False`) or immediately after a sample that raised `non_claim_error` (no point continuing to sample a broken contract).
- Aggregation per claim across the samples actually taken: `fail_count == total` → `stable-fail`; `pass_count / total >= 1 - flaky_threshold` → `stable-pass`; else `flaky`. This is asymmetric by design — a fail verdict is never asserted on mixed evidence (v1c §36's sign-reversal argument).
- Zero-samples-taken branch (budget exhausted before even one full probe sweep): every claim resolves `flaky` for the cycle. To keep `CycleSamples.final` non-`None` for the harness's bookkeeping, still run **one unbudgeted, probe-free** `liminate.run()` against `values_base` alone purely for observability (costs no probe budget, and its pass/fail verdicts are discarded in favor of the honest `flaky` outcome).

```python
# src/liminate_invariant/acquisition.py (part 2 of 2 -- appended to the file from Task 2)

FAILURE_STATUSES = frozenset({"PACK_VERB_FAILURE", "REQUIREMENT_NOT_MET", "PROHIBITION_VIOLATED"})
NON_CLAIM_ERROR_STATUSES = frozenset({"ERROR_PARSE", "ERROR_SEMANTIC", "ERROR_RUNTIME"})


class _Budget:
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
        if r.source is not None and r.source.strip() in claims_set:
            if status_name in FAILURE_STATUSES:
                claim_name = r.source.strip()
                per_claim_pass[claim_name] = False
                envelope = dict(r.metadata or {})
                envelope.update({
                    "claim": claim_name, "line": r.line,
                    "status": status_name, "message": r.message,
                })
                failures.append(envelope)
        elif status_name in NON_CLAIM_ERROR_STATUSES:
            non_claim_error = True
    return per_claim_pass, failures, non_claim_error


def _run_sample(contract: str, values: dict[str, str], claims: list[str], domain_packs: list):
    source = compose_source(contract, values)
    result = run(source, domain_packs=domain_packs, auto_confirm_amber=True, enter_phase2=False)
    return (result, *_evaluate_sample(result, claims))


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

    return CycleSamples(claim_states, last_failures, last_result, samples_taken, probe_runs, non_claim_error)
```

Add to `tests/test_acquisition.py`:

```python
from liminate_invariant.acquisition import _Budget, stabilize_cycle

CONTRACT = "require probe-value is equal to \"ok\"\n"


def _scripted_probe(returns):
    it = iter(returns)
    return lambda: next(it)


def test_stabilize_all_pass_is_stable_pass():
    probes = {"probe-value": _scripted_probe(["ok", "ok", "ok"])}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(None))
    assert cs.claim_states == {'require probe-value is equal to "ok"': "stable-pass"}


def test_stabilize_two_of_three_pass_is_stable_pass():
    probes = {"probe-value": _scripted_probe(["ok", "ok", "bad"])}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(None))
    assert cs.claim_states == {'require probe-value is equal to "ok"': "stable-pass"}


def test_stabilize_one_of_three_pass_is_flaky():
    probes = {"probe-value": _scripted_probe(["ok", "bad", "bad"])}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(None))
    assert cs.claim_states == {'require probe-value is equal to "ok"': "flaky"}


def test_stabilize_zero_of_three_pass_is_stable_fail():
    probes = {"probe-value": _scripted_probe(["bad", "bad", "bad"])}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(None))
    assert cs.claim_states == {'require probe-value is equal to "ok"': "stable-fail"}


def test_budget_smaller_than_k_times_probes_stops_early():
    probes = {"probe-value": _scripted_probe(["ok"] * 10)}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(1))
    assert cs.samples == 0  # budget=1 can't afford even one probe sweep (needs 1... )


def test_zero_budget_is_flaky():
    probes = {"probe-value": _scripted_probe(["ok"] * 10)}
    cs = stabilize_cycle(CONTRACT, {}, probes, identify_claims(CONTRACT, []), [], 3, 0.34, _Budget(0))
    assert cs.claim_states == {'require probe-value is equal to "ok"': "flaky"}
    assert cs.samples == 0
```

Note on `test_budget_smaller_than_k_times_probes_stops_early`: with exactly one probe and `_Budget(1)`, one full sweep (1 probe) IS affordable, so pick a budget value that genuinely stops mid-K for the "stops early" assertion — e.g. two probes with `_Budget(3)` (affords 1 sweep of 2, not a 2nd). Verify the exact arithmetic when implementing and adjust the test's probe count/budget to unambiguously exercise the early-stop branch (`samples_taken == 1`, not 3) as well as a separate `_Budget(0)` case for the zero-samples branch.

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/pytest tests/test_acquisition.py tests/test_inherited_extraction.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/liminate_invariant/acquisition.py tests/test_acquisition.py
git commit -m "feat: add K-sample stabilization layer"
```

---

## Task 3: `harness.py` — the cycle loop

**Interfaces:**
- Consumes: `identify_claims`, `extract_inherited_handlers`, `stabilize_cycle`, `_Budget` from `acquisition.py`; `AgentTask/AgentResponse/ClaimOutcome/CycleReport/InvariantResult` from `types.py`.
- Produces: `run(contract, agent, *, probes=None, domain_packs=None, max_cycles=5, stabilization_k=3, flaky_threshold=0.34, acquisition_budget=None, narratia=None, on_cycle=None) -> InvariantResult`.

**Design decisions locked in during planning (both verified against the given acceptance criteria, not just the prose description):**
- **Stall escalation timing:** the acceptance criteria say escalation lands "at cycle 3" for a claim that fails identically every cycle, described as "two consecutive identical stable-fails **after the first**". A literal "identical failure_id in 2 consecutive cycles" reading (matching cycle 1 against cycle 2) would escalate at cycle 2, contradicting the explicit cycle-3 example. Implementation: track a **match-streak** per claim — cycle 1 establishes the fingerprint (streak stays 0, nothing to compare against yet), cycle 2 matching cycle 1 raises the streak to 1 (still no escalation), cycle 3 matching cycle 2 raises it to 2 → escalate. This reproduces "at cycle 3" exactly.
- **Flaky escalation timing:** P7 says "after two consecutive flaky cycles" with no cycle-3-style caveat in its acceptance bullet, and flaky has no fingerprint to "establish" first — every flaky cycle counts from the start. Implementation: a simple consecutive-flaky counter, escalate when it reaches 2 (i.e. at the 2nd flaky cycle in a row). This is intentionally asymmetric with the stall counter; document why in a code comment.
- **`_failure_id`:** `(claim_name, envelope.get("failure_type", envelope.get("status")), repr(sorted(remaining.items())))` where `remaining` excludes `claim`, `line`, `status`, `message`, `failure_type` — i.e. only the verb-specific metadata slots (`condition`, `actual`, `verb`, `pack`, ...) participate in identity, not the line number (which can legitimately shift) or the free-text message.
- Non-claim errors (`CycleSamples.non_claim_error`) do not skip per-claim bookkeeping for that cycle (claims can still legitimately resolve verified/corrected off the same result stream) — they only force `converged=False` at the end and stop the loop from iterating further. Any claim left unresolved when the loop exits (either via `non_claim_error` or the `max_cycles` boundary) gets resolved by the shared finalization block based on its last known stabilized state (`flaky` → `"ground will not stabilize"`, `stable-fail` → `"claim will not converge"`).

```python
# src/liminate_invariant/harness.py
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
    fail_fid = {c: None for c in claims}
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
                    corrections[c].append(f"cycle {cycle}: re-acquired grounds (K={stabilization_k})")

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
            name=c, status=status[c], escalation_reason=escalation_reason[c],
            cycles=cycles_seen[c], corrections=corrections[c], handler=None,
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
```

- [ ] **Step 1-2: Write and run the failing tests** — create `tests/test_harness.py` covering (write these as literal scripted-agent closures, no LLM):
  1. `test_all_claims_pass_cycle_one` — agent always returns the right value → every claim `verified`, `converged=True`, `total_cycles=1`.
  2. `test_agent_fixes_claim_on_cycle_two` → `corrected`, `corrections` non-empty, `converged=True`.
  3. `test_never_fixed_escalates_at_cycle_three` — agent always returns the same wrong value → `escalated`/`"claim will not converge"`, `total_cycles == 3` (loop stops early, doesn't burn to `max_cycles=5`).
  4. `test_partial_pass_one_stalls_one_passes` — two claims, one always right, one always wrong → passing claim `verified`, `converged=False`, and the passing claim's own status/cycles unaffected by the other's escalation.
  5. `test_flaky_probe_escalates_after_two_consecutive_flaky_cycles` — scripted probe alternating so every cycle's K-sample lands in the flaky band → `escalated`/`"ground will not stabilize"`.
  6. `test_about_topic_contract_runs_cleanly` — contract with an `about` line, injection placement doesn't break parsing.
  7. `test_broken_contract_terminates_immediately` — a non-claim line with a parse error → `converged=False` immediately, doesn't run further cycles.
  8. `test_max_cycles_one_failing_claim_escalates_at_boundary` — `max_cycles=1`, claim fails once → `escalated` via the boundary path (not the 2-match streak, since only 1 cycle ran).
  9. `test_failure_envelopes_reach_agent_with_metadata_verbatim` — assert `task.failures[0]["condition"]` / `["actual"]` survive untouched into cycle 2's `AgentTask`.
  10. `test_on_cycle_receives_one_report_per_cycle` — a list-appending sink, assert per-cycle counts line up.
  11. `test_narratia_not_none_raises_not_implemented` — `run(..., narratia=object())` → `pytest.raises(NotImplementedError)`.

- [ ] **Step 3: Implement** (code above)
- [ ] **Step 4: Run full suite, verify all pass** — `.venv/bin/pytest tests/test_harness.py -v`
- [ ] **Step 5: Commit**

```bash
git add src/liminate_invariant/harness.py tests/test_harness.py
git commit -m "feat: add the Invariant cycle loop (harness.run)"
```

---

## Task 4: `simple.py` — the quick-start adapter

**Interfaces:**
- Consumes: `AgentTask`, `AgentResponse` from `types.py`.
- Produces: `simple(fn: Callable[[str], str], *, source: str) -> Callable[[AgentTask], AgentResponse]`.

```python
# src/liminate_invariant/simple.py
"""simple() -- the quick-start on-ramp, not the recommended integration.

The structured (AgentTask -> AgentResponse) interface exists because
prompt-string serialization discards machine-readable failure identity.
Wrap a plain string-in/string-out function with simple() to get moving
fast; prefer the structured interface for production integrations.
"""

from __future__ import annotations

from typing import Callable

from .types import AgentResponse, AgentTask

_ENVELOPE_ADDITIVE_KEYS = frozenset({"claim", "line", "status", "message", "failure_type"})


def _render_prompt(task: AgentTask) -> str:
    lines = [task.contract]
    if task.failures:
        lines.append("")
        lines.append(f"Cycle {task.cycle} failures:")
        for f in task.failures:
            lines.append(f"- claim: {f.get('claim')}")
            lines.append(f"  failure_type: {f.get('failure_type', f.get('status'))}")
            lines.append(f"  message: {f.get('message')}")
            for key in sorted(f.keys() - _ENVELOPE_ADDITIVE_KEYS):
                lines.append(f"  {key}: {f[key]}")
    return "\n".join(lines)


def simple(fn: Callable[[str], str], *, source: str) -> Callable[[AgentTask], AgentResponse]:
    def _adapter(task: AgentTask) -> AgentResponse:
        output = fn(_render_prompt(task))
        return AgentResponse(claims={source: output})

    return _adapter
```

- [ ] **Step 1-2:** `tests/test_simple.py` — `test_simple_round_trip_converges` (drive a full `harness.run()` with a `simple()`-wrapped lambda that reads the failure block from the prompt string and fixes its next output; assert `converged=True`); `test_prompt_contains_contract_and_cycle_two_failure_details`.
- [ ] **Step 3:** implement (above)
- [ ] **Step 4:** `.venv/bin/pytest tests/test_simple.py -v` — PASS
- [ ] **Step 5:**

```bash
git add src/liminate_invariant/simple.py tests/test_simple.py
git commit -m "feat: add simple() adapter"
```

---

## Task 5: `narratia.py` — Protocol stub

```python
# src/liminate_invariant/narratia.py
"""Narratia protocol (v2 section 44) -- ships as a Protocol only in this
build; the validation gate, reference implementation, and anti-flooding
are build 3. Recorded here without being implemented:

1. Deterministic validation gate: every proposal is parsed and checked
   for contradictions against the existing contract before acceptance.
   A bad proposal from Narratia is "an invalid proposal" or "a bad
   handler" -- never described any other way. One error-fed retry;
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
```

No test file required (a `Protocol` has no runtime behavior beyond structural typing); `test_harness.py`'s `test_narratia_not_none_raises_not_implemented` covers its only integration point.

- [ ] Commit:

```bash
git add src/liminate_invariant/narratia.py
git commit -m "feat: add Narratia protocol stub"
```

---

## Task 6: `__init__.py`, `pyproject.toml` finalization, `README.md`

```python
# src/liminate_invariant/__init__.py
"""Invariant by Liminate -- a deterministic claim-verification
correction harness for AI agents, built on liminate.run().

    import liminate_invariant as invariant
"""

from .harness import run
from .narratia import Narratia
from .simple import simple
from .types import AgentResponse, AgentTask, ClaimOutcome, CycleReport, InvariantResult

__all__ = [
    "run",
    "simple",
    "Narratia",
    "AgentTask",
    "AgentResponse",
    "ClaimOutcome",
    "CycleReport",
    "InvariantResult",
]
```

`pyproject.toml`: already scaffolded with `name = "liminate-invariant"`, `version = "0.1.0"`, `requires-python = ">=3.11"`, `liminate>=0.15.1,<0.16`, src layout, pytest config. Add a `dev` optional-dependencies group for `pytest`.

`README.md`: replace the scaffold placeholder with the real bootstrap README per build-prompt section 8 — one-paragraph description, the alias-idiom code block, the status set + both escalation reason strings verbatim, a `simple()` quick start, a one-line note that Narratia ships next. Scrub for every section-7 banned term before committing.

- [ ] Write `__init__.py`, update `pyproject.toml`, write `README.md`.
- [ ] `.venv/bin/pip install -e .` again (re-resolve), `.venv/bin/python -c "import liminate_invariant as invariant; print(invariant.run, invariant.simple, invariant.Narratia)"` — verify no import errors.
- [ ] Commit:

```bash
git add src/liminate_invariant/__init__.py pyproject.toml README.md
git commit -m "feat: finalize package exports, packaging, and README"
```

---

## Task 7: Invariant greps + full suite + manual gate

- [ ] `.venv/bin/pytest -q` — full suite, record pass count.
- [ ] `grep -rn "from liminate\." src/` — must be empty.
- [ ] Run the section-11 banned-word grep (excluding `.git`) — must be empty.
- [ ] Self-check sweep (not explicitly mandated by section 11 but required by Consistency Invariant 7): `grep -rniE "interpreter|programming language|snapshot|analysis engine" src/ README.md tests/` and manually judge any `register`/`structural`/`cluster` hits for whether they're our own product copy (banned) vs. incidental (e.g. a variable named `cluster` would be fine; describing Invariant's own behavior as "structural" would not).
- [ ] Produce one full `InvariantResult` repr from the corrected-claim scenario test (Task 3, test 2) for the gate paste.
- [ ] Present to Rob: test count, the `InvariantResult` repr, and the README. Wait for "Gate passed" before proceeding to section FINAL (push + PR).

---

## Self-Review Notes (from the plan-writing pass)

- **Spec coverage:** all nine implementation pins (P1-P9) are addressed: P1/P2/P3 in `compose_source`+`stabilize_cycle`, P4 in `identify_claims`, P5 in `harness._failure_id`, P6 in `stabilize_cycle`'s aggregation, P7 in the harness's two streak counters, P8 in `non_claim_error` handling, P9 in `simple()`'s `source=` kwarg. All six consistency invariants have an explicit check in Task 7.
- **Known spec ambiguity resolved during planning, not left as a TODO:** the stall-escalation cycle count (2 vs 3) — resolved in favor of matching the concrete acceptance-criteria example (cycle 3), documented inline in Task 3 and to be called out explicitly in the PR description as a judgment call, not silently guessed.
- **Type consistency:** `CycleSamples`, `_Budget`, `_failure_id`, `_find_failure_envelope` names are used identically between Task 2b's acquisition code and Task 3's harness code that imports them.
