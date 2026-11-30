from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.hearing.domain.approval import approves

WORDS = st.sampled_from(("yes", "hm", "all right", "that's it"))


@given(st.lists(WORDS, min_size=1, max_size=5))
def test_any_run_of_words_of_approval_approves(said: list[str]) -> None:
    assert approves(", ".join(said), frozenset({"yes", "hm", "all right", "that's it"}))


@given(st.text())
def test_no_transcript_approves_without_words_of_approval(text: str) -> None:
    assert not approves(text, frozenset())
