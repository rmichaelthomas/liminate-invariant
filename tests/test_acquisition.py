import pytest

from liminate_invariant.acquisition import (
    _Budget,
    compose_source,
    identify_claims,
    stabilize_cycle,
)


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


PROBE_CONTRACT = 'require probe-value is equal to "ok"\n'
PROBE_CLAIM = 'require probe-value is equal to "ok"'


def _scripted_probe(returns):
    it = iter(returns)
    return lambda: next(it)


def test_stabilize_all_pass_is_stable_pass():
    probes = {"probe-value": _scripted_probe(["ok", "ok", "ok"])}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(None),
    )
    assert cs.claim_states == {PROBE_CLAIM: "stable-pass"}
    assert cs.samples == 3


def test_stabilize_two_of_three_pass_is_stable_pass():
    probes = {"probe-value": _scripted_probe(["ok", "ok", "bad"])}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(None),
    )
    assert cs.claim_states == {PROBE_CLAIM: "stable-pass"}


def test_stabilize_one_of_three_pass_is_flaky():
    probes = {"probe-value": _scripted_probe(["ok", "bad", "bad"])}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(None),
    )
    assert cs.claim_states == {PROBE_CLAIM: "flaky"}


def test_stabilize_zero_of_three_pass_is_stable_fail():
    probes = {"probe-value": _scripted_probe(["bad", "bad", "bad"])}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(None),
    )
    assert cs.claim_states == {PROBE_CLAIM: "stable-fail"}
    assert len(cs.failures) == 1
    assert cs.failures[0]["claim"] == PROBE_CLAIM


def test_no_probes_takes_exactly_one_sample():
    cs = stabilize_cycle(
        PROBE_CONTRACT, {"probe-value": "ok"}, None, [PROBE_CLAIM], [], 3, 0.34, _Budget(None),
    )
    assert cs.samples == 1
    assert cs.probe_runs == 0
    assert cs.claim_states == {PROBE_CLAIM: "stable-pass"}


def test_budget_smaller_than_k_times_probes_stops_early():
    # K=3, 1 probe/sample => needs budget 3 to complete all K; budget=2
    # affords exactly 2 samples before the 3rd is unaffordable.
    probes = {"probe-value": _scripted_probe(["ok"] * 10)}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(2),
    )
    assert cs.samples == 2
    assert cs.probe_runs == 2


def test_zero_budget_is_flaky():
    probes = {"probe-value": _scripted_probe(["ok"] * 10)}
    cs = stabilize_cycle(
        PROBE_CONTRACT, {}, probes, [PROBE_CLAIM], [], 3, 0.34, _Budget(0),
    )
    assert cs.claim_states == {PROBE_CLAIM: "flaky"}
    assert cs.samples == 0
    assert cs.probe_runs == 0
    assert cs.final is not None
