from typing import Final

from voice_bridge.features.control.abilities.take_orders.domain.orders import (
    LONGEST_SENTENCE,
    NothingToSay,
    Notification,
    TooLong,
    UnknownKind,
    notification_of,
    reason,
)

EXPIRIES: Final = {"timer": 60.0, "task": 600.0}


def test_a_sentence_of_a_known_kind_is_a_notification_that_expires_after_its_kind_s_delay() -> None:
    assert notification_of("Your tea is ready.", "timer", EXPIRIES) == Notification(
        sentence="Your tea is ready.", kind="timer", expires_after=60.0
    )


def test_the_spaces_and_line_breaks_of_a_sentence_are_joined() -> None:
    assert notification_of("  Your tea\n is   ready. ", "task", EXPIRIES) == Notification(
        sentence="Your tea is ready.", kind="task", expires_after=600.0
    )


def test_a_kind_the_settings_do_not_know_is_refused_with_the_known_kinds() -> None:
    assert notification_of("Your tea is ready.", "alarm", EXPIRIES) == UnknownKind(
        kind="alarm", known=("task", "timer")
    )


def test_a_kind_is_known_by_its_exact_name() -> None:
    assert notification_of("Your tea is ready.", "Timer", EXPIRIES) == UnknownKind(
        kind="Timer", known=("task", "timer")
    )


def test_a_sentence_of_only_spaces_is_refused() -> None:
    assert notification_of(" \n ", "timer", EXPIRIES) == NothingToSay()


def test_a_sentence_as_long_as_the_longest_allowed_is_a_notification() -> None:
    assert notification_of("a" * LONGEST_SENTENCE, "timer", EXPIRIES) == Notification(
        sentence="a" * LONGEST_SENTENCE, kind="timer", expires_after=60.0
    )


def test_a_sentence_longer_than_the_longest_allowed_is_refused() -> None:
    assert notification_of("a" * (LONGEST_SENTENCE + 1), "timer", EXPIRIES) == TooLong(
        length=LONGEST_SENTENCE + 1, longest=LONGEST_SENTENCE
    )


def test_the_longest_sentence_holds_a_few_spoken_sentences() -> None:
    assert LONGEST_SENTENCE == 300


def test_an_unknown_kind_says_which_kinds_are_known() -> None:
    assert (
        reason(UnknownKind(kind="alarm", known=("task", "timer"))) == "unknown kind 'alarm': the kinds are task, timer"
    )


def test_a_sentence_with_nothing_to_say_says_so() -> None:
    assert reason(NothingToSay()) == "the sentence says nothing"


def test_a_sentence_too_long_says_its_length_and_the_longest() -> None:
    assert reason(TooLong(length=301, longest=300)) == "the sentence holds 301 characters, at most 300"
