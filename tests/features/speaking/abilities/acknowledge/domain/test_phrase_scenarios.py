import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked

scenarios("phrase.feature")

RULES = PhraseRules(most_words=5, forbidden=(r"\bI will\b", r"\bassistant\b"))


def unescaped(text: str) -> str:
    return text.replace("\\n", "\n")


@pytest.fixture
def last() -> str | None:
    return None


@given(parsers.parse('"{sentence}" was said just before'), target_fixture="last")
def said_before(sentence: str) -> str:
    return sentence


@when(parsers.parse('the phrase "{phrase}" is checked'), target_fixture="outcome")
def check(phrase: str, last: str | None) -> str | PhraseRefused:
    return checked(unescaped(phrase), RULES, last=last)


@then(parsers.parse('"{sentence}" is said'))
def said(outcome: str | PhraseRefused, sentence: str) -> None:
    assert outcome == sentence


@then(parsers.parse("the phrase is refused as {reason}"))
def refused(outcome: str | PhraseRefused, reason: str) -> None:
    assert isinstance(outcome, PhraseRefused)
    assert outcome.reason == reason
