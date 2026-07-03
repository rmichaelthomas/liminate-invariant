import pytest

from liminate_invariant.harness import run
from liminate_invariant.types import AgentResponse, CycleReport

SINGLE_CLAIM_CONTRACT = (
    "about a gate\n\n"
    'require build-status is equal to "green"\n'
)

TWO_CLAIM_CONTRACT = (
    "about a gate\n\n"
    'require build-status is equal to "green"\n'
    'require lint-status is equal to "clean"\n'
)

BROKEN_CONTRACT = (
    "about a gate\n\n"
    'require build-status is equal to "green"\n'
    "remember a number called\n"
)


def _agent_always(value, key="build-status"):
    def agent(task):
        return AgentResponse(claims={key: value})
    return agent


def _agent_fixes_from_cycle_two(bad, good, key="build-status"):
    def agent(task):
        value = good if task.cycle >= 2 else bad
        return AgentResponse(claims={key: value})
    return agent


def test_all_claims_pass_cycle_one():
    result = run(SINGLE_CLAIM_CONTRACT, _agent_always("green"))
    assert len(result.claims) == 1
    claim = result.claims[0]
    assert claim.status == "verified"
    assert claim.escalation_reason is None
    assert claim.cycles == 1
    assert result.converged is True
    assert result.total_cycles == 1


def test_agent_fixes_claim_on_cycle_two():
    agent = _agent_fixes_from_cycle_two("red", "green")
    result = run(SINGLE_CLAIM_CONTRACT, agent)
    claim = result.claims[0]
    assert claim.status == "corrected"
    assert claim.corrections == ["cycle 1: re-elicited claims from agent"]
    assert result.converged is True
    assert result.total_cycles == 2


def test_never_fixed_escalates_at_cycle_three():
    result = run(SINGLE_CLAIM_CONTRACT, _agent_always("red"))
    claim = result.claims[0]
    assert claim.status == "escalated"
    assert claim.escalation_reason == "claim will not converge"
    assert result.total_cycles == 3
    assert result.converged is False


def test_partial_pass_one_stalls_one_passes():
    def agent(task):
        return AgentResponse(claims={"build-status": "green", "lint-status": "dirty"})

    result = run(TWO_CLAIM_CONTRACT, agent)
    by_name = {c.name: c for c in result.claims}
    build_claim = by_name['require build-status is equal to "green"']
    lint_claim = by_name['require lint-status is equal to "clean"']

    assert build_claim.status == "verified"
    assert build_claim.cycles == 1
    assert lint_claim.status == "escalated"
    assert lint_claim.escalation_reason == "claim will not converge"
    assert result.converged is False


def test_flaky_probe_escalates_after_two_consecutive_flaky_cycles():
    contract = 'require probe-value is equal to "ok"\n'
    pattern = ["ok", "bad", "bad"] * 2  # 1/3 pass ratio each cycle -> flaky both cycles
    it = iter(pattern)
    probes = {"probe-value": lambda: next(it)}

    def agent(task):
        return AgentResponse(claims={})

    result = run(contract, agent, probes=probes)
    claim = result.claims[0]
    assert claim.status == "escalated"
    assert claim.escalation_reason == "ground will not stabilize"
    assert result.total_cycles == 2


def test_about_topic_contract_runs_cleanly():
    result = run(SINGLE_CLAIM_CONTRACT, _agent_always("green"))
    assert result.converged is True
    assert result.final is not None


def test_broken_contract_terminates_immediately():
    result = run(BROKEN_CONTRACT, _agent_always("green"))
    assert result.converged is False
    assert result.total_cycles == 1


def test_max_cycles_one_failing_claim_escalates_at_boundary():
    result = run(SINGLE_CLAIM_CONTRACT, _agent_always("red"), max_cycles=1)
    claim = result.claims[0]
    assert claim.status == "escalated"
    assert claim.escalation_reason == "claim will not converge"
    assert result.total_cycles == 1


def test_failure_envelopes_reach_agent_with_metadata_verbatim():
    seen_tasks = []

    def agent(task):
        seen_tasks.append(task)
        value = "green" if task.cycle >= 2 else "red"
        return AgentResponse(claims={"build-status": value})

    run(SINGLE_CLAIM_CONTRACT, agent)
    assert len(seen_tasks) == 2
    cycle_two_failures = seen_tasks[1].failures
    assert len(cycle_two_failures) == 1
    envelope = cycle_two_failures[0]
    assert envelope["verb"] == "require"
    assert envelope["condition"] == "build-status is equal to green"
    assert envelope["actual"] == "build-status is red."
    assert envelope["claim"] == 'require build-status is equal to "green"'
    assert envelope["status"] == "REQUIREMENT_NOT_MET"


def test_on_cycle_receives_one_report_per_cycle():
    reports = []
    agent = _agent_fixes_from_cycle_two("red", "green")
    run(SINGLE_CLAIM_CONTRACT, agent, on_cycle=reports.append)
    assert len(reports) == 2
    assert all(isinstance(r, CycleReport) for r in reports)
    assert [r.cycle for r in reports] == [1, 2]
    assert reports[0].claim_states == {'require build-status is equal to "green"': "stable-fail"}
    assert reports[1].claim_states == {'require build-status is equal to "green"': "stable-pass"}


def test_narratia_not_none_raises_not_implemented():
    with pytest.raises(NotImplementedError):
        run(SINGLE_CLAIM_CONTRACT, _agent_always("green"), narratia=object())
