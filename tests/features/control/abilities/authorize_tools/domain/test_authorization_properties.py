from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    Signature,
    signature,
    to_ask,
)

SCHEMAS = st.sampled_from([{}, {"type": "object"}, {"type": "object", "properties": {"at": {"type": "number"}}}])
SIGNATURES = st.lists(st.builds(signature, st.sampled_from(["start", "stop", "lap"]), SCHEMAS))


@given(SIGNATURES)
def test_a_sheet_listing_what_was_accepted_asks_nothing(accepted: list[Signature]) -> None:
    assert to_ask(accepted, accepted) == ()


@given(SIGNATURES, SIGNATURES)
def test_a_sheet_that_only_drops_commands_asks_nothing(accepted: list[Signature], extra: list[Signature]) -> None:
    assert to_ask([*accepted, *extra], accepted) == ()


@given(SIGNATURES, SIGNATURES)
def test_what_needs_asking_is_new_to_the_acceptance(accepted: list[Signature], drawn: list[Signature]) -> None:
    assert set(to_ask(accepted, drawn)).isdisjoint(accepted)


@given(SIGNATURES, SIGNATURES)
def test_what_needs_asking_comes_from_the_new_sheet(accepted: list[Signature], drawn: list[Signature]) -> None:
    assert set(to_ask(accepted, drawn)) <= set(drawn)
