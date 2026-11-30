from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.understanding.abilities.understand.domain.ports import Scores
from voice_bridge.features.understanding.abilities.understand.implementation.understand import (
    Understanding,
    follow,
)
from voice_bridge.features.understanding.domain.meaning import Meaning, Route

ROUTES = (
    Route(name="stop", threshold=0.75, stops=True, answers=False),
    Route(name="yes", threshold=0.5, stops=False, answers=False),
)
STOP = Meaning(route=0, score=0.9, stops=True, answers=False, ranking=(("stop", 0.9), ("yes", 0.2)))
YES = Meaning(route=1, score=0.8, stops=False, answers=False, ranking=(("yes", 0.8), ("stop", 0.1)))
ALLOWED = frozenset({"mcp__voice__reply"})


@dataclass
class KeywordScores:
    asked: list[str] = field(default_factory=list)

    def __call__(self, text: str) -> Sequence[float]:
        self.asked.append(text)
        return (0.9, 0.2) if "stop" in text.lower() else (0.1, 0.8)


def understanding(scores: Scores) -> Understanding:
    return Understanding(scores=scores, routes=ROUTES)


def test_words_are_understood_from_their_scores() -> None:
    assert understanding(KeywordScores())("Stop.") == STOP


def test_words_are_scored_without_their_surrounding_spaces() -> None:
    scores = KeywordScores()
    _ = understanding(scores)("  Oui.  ")
    assert scores.asked == ["Oui."]


def test_the_same_words_are_scored_once() -> None:
    scores = KeywordScores()
    understood = understanding(scores)
    _ = understood("Oui.")
    _ = understood("Oui.")
    assert scores.asked == ["Oui."]


def test_new_words_are_scored_again() -> None:
    understood = understanding(KeywordScores())
    _ = understood("Stop.")
    assert understood("Oui.") == YES


def test_words_close_to_no_route_are_understood_as_nothing() -> None:
    understood = Understanding(
        scores=KeywordScores(), routes=(Route(name="stop", threshold=0.95, stops=True, answers=False), ROUTES[1])
    )
    assert understood("Stop.").route is None


HIGHER_STOP = (Route(name="stop", threshold=0.95, stops=True, answers=False), ROUTES[1])


def rerouted_after(words: str) -> Understanding:
    understood = understanding(KeywordScores())
    _ = understood(words)
    understood.reroute(HIGHER_STOP)
    return understood


def test_rerouted_words_are_understood_with_the_new_thresholds() -> None:
    assert rerouted_after("Stop.")("Stop.").route is None


def test_the_routes_are_replaced_by_the_new_ones() -> None:
    assert rerouted_after("Stop.").routes == HIGHER_STOP


@dataclass
class WatchedFlag:
    up: bool = False
    hoisted: int = 0

    def hoist(self) -> None:
        self.hoisted += 1
        self.up = True

    def lower(self) -> bool:
        was_up, self.up = self.up, False
        return was_up


def followed(*meanings: Meaning) -> WatchedFlag:
    flag = WatchedFlag()
    for meaning in meanings:
        follow(flag, meaning)
    return flag


def test_a_stop_raises_the_flag() -> None:
    assert followed(STOP).up


def test_a_stop_after_a_stop_keeps_the_flag() -> None:
    assert followed(STOP, STOP).up


def test_the_next_message_lowers_the_flag() -> None:
    assert not followed(STOP, YES).up


def test_a_message_without_a_flag_leaves_none() -> None:
    assert followed(YES).hoisted == 0


def test_a_stop_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(STOP)
    assert "stop asked: tools refused until the next message" in caplog.text


def test_a_stop_lifted_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(STOP, YES)
    assert "stop lifted by a new message" in caplog.text


def test_a_message_with_no_stop_to_lift_logs_no_lift(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = followed(YES)
    assert "stop lifted" not in caplog.text
