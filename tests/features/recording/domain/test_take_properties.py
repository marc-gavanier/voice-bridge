import itertools
from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.recording.domain.take import Cut, Sound, Stream, Take, advance, expired, laid, longest_gap

CUT = Cut(silence=1.5, longest=6.0)
RATE = 100
JITTER = 0.05

sounds = st.lists(
    st.builds(
        Sound,
        stream=st.sampled_from(Stream),
        pcm=st.binary(min_size=1, max_size=4).map(lambda pcm: pcm * 2),
        at=st.floats(min_value=0.0, max_value=5.0),
    )
)


def in_time(each: list[Sound]) -> list[Sound]:
    return [
        Sound(stream=sound.stream, pcm=sound.pcm, at=at)
        for sound, at in zip(each, itertools.accumulate(sound.at for sound in each), strict=True)
    ]


def takes_of(each: list[Sound]) -> tuple[Take, ...]:
    def step(
        state: tuple[tuple[Take, ...], tuple[Take, ...]], sound: Sound
    ) -> tuple[tuple[Take, ...], tuple[Take, ...]]:
        ongoing, finished = advance(state[0], sound, sound.at, CUT)
        return ongoing, (*state[1], *finished)

    ongoing, kept = reduce(step, in_time(each), ((), ()))
    return (*kept, *ongoing)


def kept_of(takes: tuple[Take, ...], stream: Stream) -> list[Sound]:
    return [sound for take in takes if take.stream is stream for sound in take.sounds]


def of_stream(each: list[Sound], stream: Stream) -> list[Sound]:
    return [sound for sound in in_time(each) if sound.stream is stream]


@given(sounds)
def test_every_sound_heard_is_kept_once_and_in_order(each: list[Sound]) -> None:
    assert kept_of(takes_of(each), Stream.HEARD) == of_stream(each, Stream.HEARD)


@given(sounds)
def test_every_sound_played_is_kept_once_and_in_order(each: list[Sound]) -> None:
    assert kept_of(takes_of(each), Stream.PLAYED) == of_stream(each, Stream.PLAYED)


@given(sounds)
def test_a_take_holds_the_sounds_of_its_stream_only(each: list[Sound]) -> None:
    assert all(sound.stream is take.stream for take in takes_of(each) for sound in take.sounds)


@given(sounds)
def test_no_take_holds_a_silence_longer_than_the_cut(each: list[Sound]) -> None:
    assert all(longest_gap(take) <= CUT.silence for take in takes_of(each))


@given(sounds)
def test_no_take_lasts_longer_than_the_longest(each: list[Sound]) -> None:
    assert all(take.last - take.start <= CUT.longest for take in takes_of(each))


def sample_bytes(seconds: float) -> int:
    return round(seconds * RATE) * 2


@given(sounds)
def test_a_laid_take_holds_all_its_sounds(each: list[Sound]) -> None:
    assert all(len(laid(take, RATE, JITTER)) >= sum(len(sound.pcm) for sound in take.sounds) for take in takes_of(each))


@given(sounds)
def test_a_laid_take_ends_with_its_last_sound(each: list[Sound]) -> None:
    assert all(laid(take, RATE, JITTER).endswith(take.sounds[-1].pcm) for take in takes_of(each))


@given(sounds)
def test_a_laid_take_lasts_at_least_as_long_as_its_sounds_spread_over_time(each: list[Sound]) -> None:
    assert all(
        len(laid(take, RATE, JITTER))
        >= sample_bytes(take.last - take.start) - sample_bytes(JITTER) + len(take.sounds[-1].pcm)
        for take in takes_of(each)
    )


@given(sounds)
def test_a_laid_take_is_made_of_whole_samples(each: list[Sound]) -> None:
    assert all(len(laid(take, RATE, JITTER)) % 2 == 0 for take in takes_of(each))


days = st.lists(st.dates().map(lambda day: day.isoformat()), unique=True)


@given(days, st.integers(min_value=1, max_value=5))
def test_the_days_kept_are_the_latest_ones(each: list[str], kept: int) -> None:
    assert sorted(set(each) - set(expired(tuple(each), kept))) == sorted(each)[-kept:]
