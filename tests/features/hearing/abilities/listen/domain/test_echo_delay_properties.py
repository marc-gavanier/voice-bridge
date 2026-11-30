from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import (
    Estimate,
    Followed,
    Following,
    followed,
    reference_delay,
    started,
)

FOLLOWING = Following(strength=0.1, agreement=0.03, longest=2.0)
SECONDS = st.integers(min_value=0, max_value=300).map(lambda hundredths: hundredths / 100)
ESTIMATES = st.lists(
    st.none() | st.builds(Estimate, delay=SECONDS, strength=st.integers(0, 10).map(lambda tenths: tenths / 10)),
    max_size=30,
)


def followed_all(echo: float, estimates: list[Estimate | None]) -> Followed:
    return reduce(lambda state, estimate: followed(state, estimate, FOLLOWING), estimates, started(echo))


def trusted_delays(estimates: list[Estimate | None]) -> set[float]:
    return {
        estimate.delay
        for estimate in estimates
        if estimate is not None
        and estimate.strength >= FOLLOWING.strength
        and FOLLOWING.agreement < estimate.delay < FOLLOWING.longest - FOLLOWING.agreement
    }


@given(SECONDS, ESTIMATES)
def test_the_echo_followed_is_where_it_started_or_a_trusted_estimate(
    echo: float, estimates: list[Estimate | None]
) -> None:
    assert followed_all(echo, estimates).echo in {echo} | trusted_delays(estimates)


@given(SECONDS, SECONDS)
def test_the_reference_is_never_early_nor_later_than_the_echo(echo: float, lead: float) -> None:
    assert 0.0 <= reference_delay(echo, lead) <= echo
