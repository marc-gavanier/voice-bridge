from dataclasses import dataclass

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules, Saying, is_echo, remember

WORDS = st.text(alphabet="abcdefghij ", min_size=1, max_size=60)
TIMES = st.floats(min_value=0.0, max_value=1000.0)
WINDOWS = st.floats(min_value=0.0, max_value=60.0)
SAYINGS = st.lists(st.builds(Saying, sentence=WORDS, at=TIMES), max_size=8).map(tuple)


@dataclass(frozen=True)
class SameWords:
    def of(self, heard: str, said: str, /) -> float:
        return float(heard == said)

    def inside(self, heard: str, said: str, /) -> float:
        return float(heard in said or said in heard)


def rules(window: float) -> EchoRules:
    return EchoRules(window=window, fewest_words=4, likeness=1.0)


@given(WORDS, TIMES, WINDOWS, st.floats(min_value=0.0, max_value=1.0))
def test_a_sentence_heard_back_whole_within_the_window_is_an_echo(
    sentence: str, at: float, window: float, share: float
) -> None:
    assert is_echo(sentence, (Saying(sentence=sentence, at=at),), at + window * share, rules(window), SameWords())


@given(WORDS, TIMES, WINDOWS)
def test_nothing_is_an_echo_when_nothing_was_said(text: str, now: float, window: float) -> None:
    assert not is_echo(text, (), now, rules(window), SameWords())


@given(SAYINGS, WORDS, TIMES, WINDOWS)
def test_the_sentence_just_said_is_always_remembered(
    recent: tuple[Saying, ...], sentence: str, at: float, window: float
) -> None:
    saying = Saying(sentence=sentence, at=at)
    assert remember(recent, saying, rules(window))[-1] == saying


@given(SAYINGS, WORDS, TIMES, WINDOWS)
def test_only_sentences_within_the_window_of_the_last_are_remembered(
    recent: tuple[Saying, ...], sentence: str, at: float, window: float
) -> None:
    remembered = remember(recent, Saying(sentence=sentence, at=at), rules(window))
    assert all(at - each.at <= window for each in remembered)
