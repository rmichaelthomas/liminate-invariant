from liminate_invariant.narratia import GateDecision, extract_deontic_lines, validate_proposal

VALID_PROPOSAL = (
    'when build-trigger is equal to "true"\n'
    '  forbid build-status is equal to "red"\n'
)


def test_valid_proposal_is_admitted_with_attributed_canonical():
    decision = validate_proposal(
        VALID_PROPOSAL,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert isinstance(decision, GateDecision)
    assert decision.admitted is True
    assert decision.error is None
    assert decision.canonical.startswith("inherited when")
    header_line = decision.canonical.split("\n")[0]
    assert header_line.endswith("from narratia")


def test_proposal_claiming_other_attribution_is_overridden_to_narratia():
    proposal = (
        'inherited when build-trigger is equal to "true" from some-other-agent\n'
        '  forbid build-status is equal to "red"\n'
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is True
    header_line = decision.canonical.split("\n")[0]
    assert header_line.endswith("from narratia")
    assert "some-other-agent" not in decision.canonical


def test_proposal_with_no_action_lines_is_rejected():
    decision = validate_proposal(
        'when build-trigger is equal to "true"\n',
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is False
    assert decision.canonical is None
    assert decision.error is not None


def test_unknown_verb_in_action_is_rejected_with_parse_message():
    proposal = (
        'when build-trigger is equal to "true"\n'
        "  self-destruct build-status\n"
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is False
    assert "recognize a command" in decision.error


def test_mixed_and_or_is_rejected_via_amber():
    proposal = (
        'when build-status is equal to "red" and lint-status is equal to "dirty" '
        'or extra-field is equal to "x"\n'
        '  forbid build-status is equal to "red"\n'
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is False
    assert "split it into two statements" in decision.error


def test_candidate_contradicting_contract_requirement_is_rejected():
    proposal = (
        'when build-trigger is equal to "true"\n'
        '  forbid build-status is equal to "green"\n'
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=['require build-status is equal to "green"'],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is False
    assert "contradiction" in decision.error.lower()


def test_same_candidate_admitted_without_the_conflicting_contract_line():
    proposal = (
        'when build-trigger is equal to "true"\n'
        '  forbid build-status is equal to "green"\n'
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is True


def test_candidate_contradicting_an_admitted_handlers_action_is_rejected():
    proposal = (
        'when build-trigger is equal to "true"\n'
        '  forbid build-status is equal to "green"\n'
    )
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=['require build-status is equal to "green"'],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is False


def test_duplicate_canonical_form_is_rejected():
    first = validate_proposal(
        VALID_PROPOSAL,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert first.admitted is True

    cosmetic_variant = (
        "when   build-trigger is equal to \"true\"\n"
        '  forbid build-status is equal to "red"\n'
    )
    second = validate_proposal(
        cosmetic_variant,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals={first.canonical},
        composition_names=set(),
    )
    assert second.admitted is False
    assert "duplicate" in second.error.lower()


def test_fenced_proposal_is_stripped_before_parsing():
    proposal = "```limn\n" + VALID_PROPOSAL + "```\n"
    decision = validate_proposal(
        proposal,
        contract_deontic_lines=[],
        admitted_action_lines=[],
        known_canonicals=set(),
        composition_names=set(),
    )
    assert decision.admitted is True


def test_extract_deontic_lines_gets_only_top_level_require_forbid():
    contract = (
        "about a gate\n\n"
        'require build-status is equal to "green"\n'
        'forbid lint-status is equal to "dirty"\n'
        "inherited when x is above 5\n"
        '  forbid x is above 5\n'
        "remember a number called y with 1\n"
    )
    lines = extract_deontic_lines(contract)
    assert lines == [
        'require build-status is equal to "green"',
        'forbid lint-status is equal to "dirty"',
    ]
