import pytest

from voice_bridge.features.hearing.domain.approval import approves

APPROVALS = frozenset({"yes", "mm-hmm", "all right", "That's it", "hm"})


@pytest.mark.parametrize("text", ["Yes.", "yes", "Mm-hmm.", "All right!", "that's it", "Yes, yes.", "Hm, all right."])
def test_words_of_approval_alone_approve(text: str) -> None:
    assert approves(text, APPROVALS)


@pytest.mark.parametrize("text", ["No.", "Yes, but wait.", "Wait.", "all", "yesterday", "Right.", "hmm"])
def test_words_that_say_more_than_approval_do_not_approve(text: str) -> None:
    assert not approves(text, APPROVALS)


def test_nothing_approves_without_words_of_approval() -> None:
    assert not approves("Yes.", frozenset())


def test_an_empty_transcript_does_not_approve() -> None:
    assert not approves("", APPROVALS)
