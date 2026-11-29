from dataclasses import dataclass, field

from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules
from voice_bridge.features.hearing.abilities.transcribe.implementation.recent_sayings import RecentSayings

RULES = EchoRules(window=20.0, fewest_words=4, likeness=0.75)


@dataclass(frozen=True)
class SameWords:
    def of(self, heard: str, said: str, /) -> float:
        return float(heard == said)

    def inside(self, heard: str, said: str, /) -> float:
        return float(heard in said or said in heard)


@dataclass
class Clock:
    now: float = field(default=0.0)

    def __call__(self) -> float:
        return self.now


def sayings(clock: Clock) -> RecentSayings:
    return RecentSayings(likeness=SameWords(), rules=RULES, clock=clock)


def heard_after_saying(sentence: str, heard: str, *, said_at: float, heard_at: float) -> bool:
    clock = Clock()
    recent = sayings(clock)
    recent.said(sentence, said_at)
    clock.now = heard_at
    return recent(heard)


def test_words_said_by_the_bridge_and_heard_back_are_its_own() -> None:
    assert heard_after_saying("Go on.", "Go on.", said_at=1.0, heard_at=2.0)


def test_words_the_bridge_did_not_say_are_not_its_own() -> None:
    assert not heard_after_saying("Go on.", "Wait.", said_at=1.0, heard_at=2.0)


def test_words_are_heard_at_the_time_of_the_clock() -> None:
    assert not heard_after_saying("Go on.", "Go on.", said_at=1.0, heard_at=1.0 + RULES.window + 0.1)


def test_nothing_is_the_bridges_own_before_it_said_anything() -> None:
    assert not sayings(Clock())("Go on.")
