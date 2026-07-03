from liminate_invariant import types as types_module
from liminate_invariant.types import (
    AgentTask,
    AgentResponse,
    ClaimOutcome,
    CycleReport,
    InvariantResult,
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
    c = ClaimOutcome(
        name="require x is equal to 1", status="verified",
        escalation_reason=None, cycles=1,
    )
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
    rep = CycleReport(
        cycle=1, samples=3, probe_runs=6, budget_remaining=94,
        claim_states={"c1": "stable-pass"}, failures=[],
    )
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
    doc = types_module.__doc__
    for word in ("verified", "corrected", "escalated", "pending"):
        assert word in doc
    assert "claim will not converge" in doc
    assert "ground will not stabilize" in doc
