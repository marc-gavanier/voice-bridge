from dataclasses import dataclass

from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules, Saying, is_echo, remember
from voice_bridge.features.hearing.abilities.transcribe.domain.ports import Likeness

RULES = EchoRules(window=20.0, fewest_words=4, likeness=0.75)
SAID_AT = 10.0
HEARD_AT = 12.0


@dataclass(frozen=True)
class SameWords:
    def of(self, heard: str, said: str, /) -> float:
        return float(heard == said)

    def inside(self, heard: str, said: str, /) -> float:
        return float(heard in said or said in heard)


@dataclass(frozen=True)
class Scored:
    whole: float
    part: float

    def of(self, _heard: str, _said: str, /) -> float:
        return self.whole

    def inside(self, _heard: str, _said: str, /) -> float:
        return self.part


@dataclass(frozen=True)
class OnlyBetween:
    heard: str
    said: str

    def of(self, heard: str, said: str, /) -> float:
        return float((heard, said) == (self.heard, self.said))

    def inside(self, _heard: str, _said: str, /) -> float:
        return 0.0


SAME = SameWords()


def said(*sentences: str) -> tuple[Saying, ...]:
    return tuple(Saying(sentence=sentence, at=SAID_AT) for sentence in sentences)


def echo(text: str, recent: tuple[Saying, ...], *, at: float = HEARD_AT, likeness: Likeness = SAME) -> bool:
    return is_echo(text, recent, at, RULES, likeness)


def test_a_sentence_heard_back_just_after_it_was_said_is_an_echo() -> None:
    assert echo("Let me look at your notes.", said("Let me look at your notes."))


def test_words_the_bridge_did_not_say_are_not_an_echo() -> None:
    assert not echo("Where is the household budget?", said("Let me look at your notes."))


def test_nothing_is_an_echo_when_the_bridge_said_nothing() -> None:
    assert not echo("Let me look at your notes.", ())


def test_a_sentence_heard_back_in_other_case_and_punctuation_is_an_echo() -> None:
    assert echo("LET me look, at your notes!", said("Let me look at your notes."))


def test_a_fragment_of_a_sentence_said_is_an_echo() -> None:
    assert echo("look at your notes", said("Let me look at your notes, then I come back."))


def test_a_fragment_across_two_sentences_in_the_order_they_played_is_an_echo() -> None:
    recent = (
        Saying(sentence="Put your headphones back on.", at=11.0),
        Saying(sentence="The bridge hears me.", at=SAID_AT),
    )
    assert echo("hears me put your headphones back", recent)


def test_a_short_answer_taken_from_a_sentence_said_is_not_an_echo() -> None:
    assert not echo("The long version.", said("Do you prefer the short version or the long version?"))


def test_a_yes_to_a_sentence_holding_it_is_not_an_echo() -> None:
    assert not echo("Yes.", said("Shall I go on, yes or no?"))


def test_a_short_sentence_heard_back_whole_is_an_echo() -> None:
    assert echo("Go on.", said("Go on."))


def test_a_short_sentence_is_compared_with_each_sentence_said() -> None:
    assert echo("Go on.", said("Let me look at your notes.", "Go on."))


def test_words_as_many_as_the_fewest_may_be_a_fragment() -> None:
    assert echo("The bridge hears me.", said("The bridge hears me."), likeness=Scored(whole=0.0, part=1.0))


def test_words_fewer_than_the_fewest_are_only_compared_whole() -> None:
    assert not echo("It hears me.", said("It hears me."), likeness=Scored(whole=0.0, part=1.0))


def test_words_heard_longer_than_all_that_was_said_are_compared_whole() -> None:
    assert not echo("Go on, and look at the household budget.", said("Go on."))


def test_words_heard_longer_than_all_that_was_said_are_compared_whole_with_it() -> None:
    likeness = OnlyBetween(heard="go on and look at the household budget", said="go on")
    assert echo("Go on, and look at the household budget.", said("Go on."), likeness=likeness)


def test_words_heard_as_long_as_what_was_said_are_compared_as_a_fragment() -> None:
    assert echo("abcd efgh ijkl mnop", said("ponm lkji hgfe dcba"), likeness=Scored(whole=0.0, part=1.0))


def test_words_as_like_as_the_likeness_are_an_echo() -> None:
    assert echo("The bridge hears me well.", said("The bridge hears me well."), likeness=Scored(whole=0.0, part=0.75))


def test_words_less_like_than_the_likeness_are_not_an_echo() -> None:
    assert not echo(
        "The bridge hears me well.", said("The bridge hears me well."), likeness=Scored(whole=0.0, part=0.74)
    )


def test_a_short_sentence_as_like_as_the_likeness_is_an_echo() -> None:
    assert echo("Go on.", said("Go on."), likeness=Scored(whole=0.75, part=0.0))


def test_a_short_sentence_less_like_than_the_likeness_is_not_an_echo() -> None:
    assert not echo("Go on.", said("Go on."), likeness=Scored(whole=0.74, part=1.0))


def test_a_sentence_said_as_long_ago_as_the_window_is_an_echo() -> None:
    assert echo("Go on.", said("Go on."), at=SAID_AT + RULES.window)


def test_a_sentence_said_longer_ago_than_the_window_is_not_an_echo() -> None:
    assert not echo("Go on.", said("Go on."), at=SAID_AT + RULES.window + 0.1)


def test_a_sentence_starting_to_play_as_the_words_are_heard_is_an_echo() -> None:
    assert echo("Go on.", said("Go on."), at=SAID_AT)


def test_a_sentence_still_to_play_is_not_an_echo() -> None:
    assert not echo("Go on.", said("Go on."), at=SAID_AT - 0.1)


def test_a_sentence_said_is_remembered() -> None:
    assert remember((), Saying(sentence="Go on.", at=SAID_AT), RULES) == (Saying(sentence="Go on.", at=SAID_AT),)


def test_a_sentence_said_as_long_ago_as_the_window_is_still_remembered() -> None:
    older = Saying(sentence="Hello.", at=SAID_AT)
    newer = Saying(sentence="Go on.", at=SAID_AT + RULES.window)
    assert remember((older,), newer, RULES) == (older, newer)


def test_a_sentence_said_longer_ago_than_the_window_is_forgotten() -> None:
    newer = Saying(sentence="Go on.", at=SAID_AT + RULES.window + 0.1)
    assert remember((Saying(sentence="Hello.", at=SAID_AT),), newer, RULES) == (newer,)
