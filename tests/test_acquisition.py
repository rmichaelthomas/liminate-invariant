import pytest

from liminate_invariant.acquisition import compose_source, identify_claims


def test_compose_source_injects_after_about_line():
    contract = "about a build gate\n\nrequire x is equal to 1\n"
    composed = compose_source(contract, {"build-output": "green"})
    lines = composed.split("\n")
    assert lines[0] == "about a build gate"
    assert lines[1] == 'remember a source called build-output with "green"'


def test_compose_source_injects_at_top_when_no_about_line():
    contract = "require x is equal to 1\n"
    composed = compose_source(contract, {"build-output": "green"})
    assert composed.startswith('remember a source called build-output with "green"')


def test_compose_source_sanitizes_quotes_and_newlines():
    composed = compose_source("require x is equal to 1", {"probe": 'said "hi"\nline2'})
    injected_line = next(
        line for line in composed.split("\n") if line.startswith("remember a source called probe")
    )
    assert "'hi'" in injected_line
    assert '"hi"' not in injected_line
    assert "line2" in injected_line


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
        "remember a number called x with 1\n"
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
        "  forbid x is above 5\n"
    )
    assert identify_claims(contract, domain_packs=[]) == []
