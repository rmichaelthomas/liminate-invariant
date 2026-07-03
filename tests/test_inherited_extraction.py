from liminate_invariant.acquisition import extract_inherited_handlers


def test_extracts_inherited_when_with_attribution():
    contract = (
        "about a gate\n\n"
        "inherited when a build fails from compliance-agent\n"
        '  show "blocked"\n'
        "  forbid x is above 5\n"
        "require x is equal to 1\n"
    )
    handlers = extract_inherited_handlers(contract)
    assert len(handlers) == 1
    assert handlers[0] == (
        "inherited when a build fails from compliance-agent\n"
        '  show "blocked"\n'
        "  forbid x is above 5"
    )


def test_extracts_inherited_when_without_attribution():
    contract = "inherited when a build fails\n  show \"blocked\"\n"
    handlers = extract_inherited_handlers(contract)
    assert handlers == ['inherited when a build fails\n  show "blocked"']


def test_no_inherited_handlers_returns_empty_list():
    assert extract_inherited_handlers("require x is equal to 1") == []
