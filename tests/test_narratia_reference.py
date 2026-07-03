from liminate_invariant.narratia import NarratiaReference

CONTRACT = 'about a gate\n\nrequire build-status is equal to "green"\n'

FAILURE = {
    "claim": 'require build-status is equal to "green"',
    "line": 3,
    "status": "REQUIREMENT_NOT_MET",
    "message": "build-status is red.",
    "verb": "require",
    "condition": "build-status is equal to green",
    "actual": "build-status is red.",
}

BLOCK_A = 'when build-status is equal to "red"\n  forbid build-status is equal to "red"'
BLOCK_B = 'when lint-status is equal to "dirty"\n  forbid lint-status is equal to "dirty"'


def test_two_blocks_separated_by_blank_line_become_two_proposals_in_order():
    def complete(prompt: str) -> str:
        return f"{BLOCK_A}\n\n{BLOCK_B}"

    ref = NarratiaReference(complete=complete)
    proposals = ref.generalize([FAILURE], CONTRACT, [])
    assert proposals == [BLOCK_A, BLOCK_B]


def test_whole_response_fenced_is_stripped():
    def complete(prompt: str) -> str:
        return f"```limn\n{BLOCK_A}\n\n{BLOCK_B}\n```"

    ref = NarratiaReference(complete=complete)
    proposals = ref.generalize([FAILURE], CONTRACT, [])
    assert proposals == [BLOCK_A, BLOCK_B]


def test_per_block_fenced_is_stripped():
    def complete(prompt: str) -> str:
        return f"```limn\n{BLOCK_A}\n```\n\n```limn\n{BLOCK_B}\n```"

    ref = NarratiaReference(complete=complete)
    proposals = ref.generalize([FAILURE], CONTRACT, [])
    assert proposals == [BLOCK_A, BLOCK_B]


def test_prompt_contains_contract_failure_details_and_dedupe_targets():
    seen_prompts = []

    def complete(prompt: str) -> str:
        seen_prompts.append(prompt)
        return BLOCK_A

    ref = NarratiaReference(complete=complete)
    ref.generalize([FAILURE], CONTRACT, ["inherited when x is above 5\n  forbid x is above 5"])

    prompt = seen_prompts[0]
    assert CONTRACT in prompt
    assert "REQUIREMENT_NOT_MET" in prompt
    assert "build-status is red." in prompt
    assert "inherited when x is above 5" in prompt


def test_generalize_calls_complete_exactly_once():
    calls = []

    def complete(prompt: str) -> str:
        calls.append(prompt)
        return BLOCK_A

    ref = NarratiaReference(complete=complete)
    ref.generalize([FAILURE], CONTRACT, [])
    assert len(calls) == 1
