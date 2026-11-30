from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked

RULES = st.builds(
    PhraseRules,
    most_words=st.integers(min_value=1, max_value=12),
    forbidden=st.lists(st.sampled_from((r"\bwill\b", r"\bassistant\b", r"stop")), max_size=3).map(tuple),
)
LAST = st.none() | st.text(max_size=40)


@given(st.text(max_size=80), RULES, LAST)
def test_a_said_phrase_never_holds_more_words_than_allowed(text: str, rules: PhraseRules, last: str | None) -> None:
    outcome = checked(text, rules, last=last)
    assert isinstance(outcome, PhraseRefused) or 0 < len(outcome.split()) <= rules.most_words


@given(st.text(max_size=80), RULES, LAST)
def test_a_said_phrase_is_never_the_last_one(text: str, rules: PhraseRules, last: str | None) -> None:
    outcome = checked(text, rules, last=last)
    assert isinstance(outcome, PhraseRefused) or last is None or outcome.casefold() != last.casefold()


@given(st.text(max_size=80), RULES)
def test_a_said_phrase_is_said_again_as_it_is(text: str, rules: PhraseRules) -> None:
    outcome = checked(text, rules, last=None)
    assert isinstance(outcome, PhraseRefused) or checked(outcome, rules, last=None) == outcome


@given(st.text(max_size=80), RULES, LAST)
def test_a_said_phrase_holds_one_line(text: str, rules: PhraseRules, last: str | None) -> None:
    outcome = checked(text, rules, last=last)
    assert isinstance(outcome, PhraseRefused) or "\n" not in outcome
