from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.hearing.abilities.listen.domain.reference import (
    NOTHING_PLAYED,
    Alignment,
    Timeline,
    heard,
    played,
    recent,
)

RATE = 100
FRAME = 2
FRAME_SECONDS = FRAME / RATE
SAMPLE = st.binary(min_size=2, max_size=2)
FRAMES = st.lists(st.lists(SAMPLE, min_size=FRAME, max_size=FRAME).map(b"".join), min_size=1, max_size=40)
MOMENTS = st.lists(st.integers(min_value=0, max_value=500).map(lambda samples: samples / RATE), max_size=20)
DELAYS = st.integers(min_value=0, max_value=100).map(lambda samples: samples / RATE)
JITTERS = st.integers(min_value=0, max_value=20).map(lambda samples: samples / RATE)
LENGTHS = st.integers(min_value=0, max_value=50)


def alignment(delay: float, jitter: float) -> Alignment:
    return Alignment(rate=RATE, delay=delay, jitter=jitter, history=0.0)


def played_at(moments: list[float], rules: Alignment) -> Timeline:
    return reduce(
        lambda timeline, at: played(timeline, b"\x01\x00" * FRAME, at, rules), sorted(moments), NOTHING_PLAYED
    )


type Event = tuple[float, int, bytes]


def in_time(frames: list[bytes], rules: Alignment) -> list[Event]:
    sent = [(1.0 + index * FRAME_SECONDS, 0, frame) for index, frame in enumerate(frames)]
    back = [(1.0 + rules.delay + index * FRAME_SECONDS, 1, bytes(FRAME * 2)) for index in range(len(frames))]
    return sorted(sent + back, key=lambda event: (event[0], event[1]))


def echoed(frames: list[bytes], rules: Alignment) -> bytes:
    def step(state: tuple[Timeline, bytes], event: Event) -> tuple[Timeline, bytes]:
        at, kind, pcm = event
        if kind == 0:
            return played(state[0], pcm, at, rules), state[1]
        timeline, reference = heard(state[0], pcm, at, rules)
        return timeline, state[1] + reference

    return reduce(step, in_time(frames, rules), (NOTHING_PLAYED, b""))[1]


def forgets_nothing_needed(moments: list[float], rules: Alignment) -> bool:
    timeline = played_at(moments, rules)
    latest = round(max(moments) * RATE)
    horizon = latest - round(rules.delay * RATE) - round(rules.jitter * RATE)
    return all(piece.end > horizon for piece in timeline.played)


def recent_lengths(timeline: Timeline) -> tuple[int, int]:
    taken = recent(timeline, 0.2, 0.4, RATE)
    return (0, 0) if taken is None else (len(taken.heard), len(taken.played))


@given(MOMENTS, LENGTHS, DELAYS, JITTERS)
def test_the_reference_is_as_long_as_the_sound_heard(
    moments: list[float], length: int, delay: float, jitter: float
) -> None:
    rules = alignment(delay, jitter)
    assert len(heard(played_at(moments, rules), b"\x00\x00" * length, 6.0, rules)[1]) == length * 2


@given(LENGTHS, DELAYS, JITTERS)
def test_without_anything_played_the_reference_is_silence(length: int, delay: float, jitter: float) -> None:
    assert heard(NOTHING_PLAYED, b"\x07\x00" * length, 3.0, alignment(delay, jitter))[1] == bytes(length * 2)


@given(FRAMES, DELAYS, JITTERS)
def test_what_comes_back_the_delay_later_is_handed_back_whole(frames: list[bytes], delay: float, jitter: float) -> None:
    assert echoed(frames, alignment(delay, jitter)) == b"".join(frames)


@given(MOMENTS.filter(bool), DELAYS, JITTERS)
def test_what_is_remembered_ends_after_the_delay_and_the_jitter_before_the_latest_sound_played(
    moments: list[float], delay: float, jitter: float
) -> None:
    assert forgets_nothing_needed(moments, alignment(delay, jitter))


@given(MOMENTS.filter(bool), LENGTHS.filter(bool), DELAYS, JITTERS)
def test_what_is_taken_lately_is_as_long_as_asked(
    moments: list[float], length: int, delay: float, jitter: float
) -> None:
    rules = Alignment(rate=RATE, delay=delay, jitter=jitter, history=1.0)
    timeline = heard(played_at(moments, rules), b"\x00\x00" * length, 6.0, rules)[0]
    assert recent_lengths(timeline) == (40, 80)
