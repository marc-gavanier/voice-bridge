import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import (
    Estimate,
    Followed,
    Following,
    followed,
    reference_delay,
    started,
)

scenarios("echo_delay.feature")

FOLLOWING = Following(strength=0.1, agreement=0.03, longest=2.0)


@given(parsers.parse("the echo is followed at {echo:g} s"), target_fixture="state")
def echo_followed_at(echo: float) -> Followed:
    return started(echo)


@given(parsers.parse("the bridge estimated {delay:g} s with a strength of {strength:g}"), target_fixture="state")
@when(parsers.parse("the bridge estimates {delay:g} s with a strength of {strength:g}"), target_fixture="state")
def bridge_estimates(state: Followed, delay: float, strength: float) -> Followed:
    return followed(state, Estimate(delay=delay, strength=strength), FOLLOWING)


@when("the bridge has nothing to estimate", target_fixture="state")
def nothing_to_estimate(state: Followed) -> Followed:
    return followed(state, None, FOLLOWING)


@when(parsers.parse("the stage takes {lead:g} s of it"), target_fixture="late")
def stage_takes(state: Followed, lead: float) -> float:
    return reference_delay(state.echo, lead)


@then(parsers.parse("the echo is followed at {echo:g} s"))
def echo_is_followed_at(state: Followed, echo: float) -> None:
    assert state.echo == echo


@then(parsers.parse("the reference comes {expected:g} s late"))
def reference_comes(late: float, expected: float) -> None:
    assert late == pytest.approx(expected)
