from liminate_invariant.harness import run
from liminate_invariant.simple import simple

CONTRACT = (
    "about a gate\n\n"
    'require build-status is equal to "green"\n'
)


def test_simple_round_trip_converges():
    def fn(prompt: str) -> str:
        return "green" if "failures:" in prompt else "red"

    agent = simple(fn, source="build-status")
    result = run(CONTRACT, agent)

    assert result.converged is True
    assert result.claims[0].status == "corrected"


def test_prompt_contains_contract_and_cycle_two_failure_details():
    prompts = []

    def fn(prompt: str) -> str:
        prompts.append(prompt)
        return "green" if "failures:" in prompt else "red"

    agent = simple(fn, source="build-status")
    run(CONTRACT, agent)

    assert len(prompts) == 2
    assert "require build-status is equal to" in prompts[0]
    assert "failures:" not in prompts[0]
    assert "Cycle 2 failures:" in prompts[1]
    assert "condition:" in prompts[1]
    assert "REQUIREMENT_NOT_MET" in prompts[1] or "failure_type:" in prompts[1]
