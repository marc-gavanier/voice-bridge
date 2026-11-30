from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.take_orders.domain.orders import (
    LONGEST_SENTENCE,
    Notification,
    notification_of,
)

KINDS = st.dictionaries(st.text(min_size=1, max_size=8), st.floats(min_value=0.1, max_value=3600.0), max_size=4)


def outcome_of(sentence: str, kind: str, expiries: dict[str, float]) -> Notification | None:
    made = notification_of(sentence, kind, expiries)
    return made if isinstance(made, Notification) else None


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_is_only_ever_of_a_known_kind_with_its_delay(
    sentence: str, kind: str, expiries: dict[str, float]
) -> None:
    made = outcome_of(sentence, kind, expiries)
    assert made is None or (made.kind in expiries and made.expires_after == expiries[made.kind])


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_says_something_never_longer_than_the_longest(
    sentence: str, kind: str, expiries: dict[str, float]
) -> None:
    made = outcome_of(sentence, kind, expiries)
    assert made is None or 0 < len(made.sentence) <= LONGEST_SENTENCE


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_holds_no_line_break(sentence: str, kind: str, expiries: dict[str, float]) -> None:
    made = outcome_of(sentence, kind, expiries)
    assert made is None or "\n" not in made.sentence
