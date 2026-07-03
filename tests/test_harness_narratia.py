from liminate_invariant.harness import run
from liminate_invariant.types import AgentResponse

SINGLE_CLAIM_CONTRACT = 'require build-status is equal to "green"\n'

TWO_CLAIM_CONTRACT = (
    'require build-status is equal to "green"\n'
    'require lint-status is equal to "clean"\n'
)

VALID_PROPOSAL = (
    'when build-status is equal to "red"\n'
    '  forbid lint-status is equal to "dirty"'
)
VALID_CANONICAL = (
    "inherited when build-status is equal to red from narratia\n"
    "  forbid lint-status is equal to dirty"
)


def _agent_fixes_from_cycle_two(bad="red", good="green", key="build-status"):
    def agent(task):
        value = good if task.cycle >= 2 else bad
        return AgentResponse(claims={key: value})
    return agent


class _ScriptedNarratia:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[list[dict]] = []

    def generalize(self, failures, contract, inherited_handlers):
        self.calls.append(failures)
        idx = len(self.calls) - 1
        return self._responses[idx] if idx < len(self._responses) else []


def test_admitted_handler_appears_in_next_cycles_task_contract_and_new_handlers():
    seen_tasks = []

    def agent(task):
        seen_tasks.append(task)
        value = "green" if task.cycle >= 2 else "red"
        return AgentResponse(claims={"build-status": value})

    narratia = _ScriptedNarratia([[VALID_PROPOSAL]])
    result = run(SINGLE_CLAIM_CONTRACT, agent, narratia=narratia)

    assert len(seen_tasks) == 2
    assert VALID_CANONICAL in seen_tasks[1].contract
    assert result.new_handlers == [VALID_CANONICAL]
    assert result.converged is True

    claim = result.claims[0]
    assert claim.status == "corrected"
    assert claim.handler == VALID_CANONICAL
    assert any("handler admitted" in c for c in claim.corrections)


def test_invalid_then_valid_retry_reaches_second_generalize_call():
    agent = _agent_fixes_from_cycle_two()
    narratia = _ScriptedNarratia([
        ["not a valid liminate block at all"],
        [VALID_PROPOSAL],
    ])
    result = run(SINGLE_CLAIM_CONTRACT, agent, narratia=narratia)

    assert len(narratia.calls) == 2
    second_call_failures = narratia.calls[1]
    rejection_records = [f for f in second_call_failures if f.get("status") == "PROPOSAL_REJECTED"]
    assert len(rejection_records) == 1
    assert rejection_records[0]["claim"] is None
    assert rejection_records[0]["proposal"] == "not a valid liminate block at all"

    assert result.new_handlers == [VALID_CANONICAL]

    claim = result.claims[0]
    assert any("an invalid proposal was rejected" in c for c in claim.corrections)
    assert any("handler admitted" in c for c in claim.corrections)


def test_anti_flooding_caps_admissions_to_distinct_discriminator_count():
    agent = _agent_fixes_from_cycle_two()
    proposals = [
        'when build-status is equal to "red"\n  forbid lint-status is equal to "dirty"',
        'when build-status is equal to "red"\n  forbid doc-status is equal to "stale"',
        'when build-status is equal to "red"\n  forbid sec-status is equal to "vulnerable"',
    ]
    narratia = _ScriptedNarratia([proposals])
    result = run(SINGLE_CLAIM_CONTRACT, agent, narratia=narratia)

    assert len(result.new_handlers) == 1

    claim = result.claims[0]
    over_budget = [c for c in claim.corrections if "over budget this cycle" in c]
    admitted = [c for c in claim.corrections if "handler admitted" in c]
    assert len(over_budget) == 2
    assert len(admitted) == 1


def test_dedupe_across_cycles_admits_the_same_handler_only_once():
    def agent(task):
        return AgentResponse(claims={"build-status": "red"})

    narratia = _ScriptedNarratia([[VALID_PROPOSAL], [VALID_PROPOSAL], [VALID_PROPOSAL]])
    result = run(SINGLE_CLAIM_CONTRACT, agent, narratia=narratia)

    assert result.new_handlers == [VALID_CANONICAL]
    claim = result.claims[0]
    assert claim.status == "escalated"
    duplicates_rejected = [c for c in claim.corrections if "duplicate of an existing rule" in c]
    assert len(duplicates_rejected) >= 1


def test_narratia_none_is_byte_identical_to_bootstrap():
    def agent(task):
        return AgentResponse(claims={"build-status": "green"})

    result = run(SINGLE_CLAIM_CONTRACT, agent)
    assert result.new_handlers == []
    assert result.converged is True
    assert result.claims[0].handler is None


def test_final_cycle_guard_never_calls_generalize():
    def agent(task):
        return AgentResponse(claims={"build-status": "red"})

    narratia = _ScriptedNarratia([[VALID_PROPOSAL]])
    result = run(SINGLE_CLAIM_CONTRACT, agent, narratia=narratia, max_cycles=1)

    assert narratia.calls == []
    assert result.total_cycles == 1
    assert result.new_handlers == []


def test_partial_pass_converged_semantics_unaffected_by_admissions():
    def agent(task):
        return AgentResponse(claims={"build-status": "green", "lint-status": "dirty"})

    narratia = _ScriptedNarratia([[VALID_PROPOSAL], [VALID_PROPOSAL]])
    result = run(TWO_CLAIM_CONTRACT, agent, narratia=narratia)

    by_name = {c.name: c for c in result.claims}
    build_claim = by_name['require build-status is equal to "green"']
    lint_claim = by_name['require lint-status is equal to "clean"']

    assert build_claim.status == "verified"
    assert build_claim.handler is None
    assert lint_claim.status == "escalated"
    assert result.converged is False
    assert len(result.new_handlers) >= 1
