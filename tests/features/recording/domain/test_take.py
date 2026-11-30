from datetime import UTC, datetime
from functools import reduce
from pathlib import PurePath

import pytest

from voice_bridge.features.recording.domain.take import (
    Cut,
    Sound,
    Stream,
    Take,
    advance,
    begin,
    expired,
    extend,
    file_name,
    is_over,
    laid,
    longest_gap,
)

TWENTY_MS = bytes(1920)
CUT = Cut(silence=1.5, longest=60.0)


def heard(at: float) -> Sound:
    return Sound(stream=Stream.HEARD, pcm=TWENTY_MS, at=at)


def played(at: float) -> Sound:
    return Sound(stream=Stream.PLAYED, pcm=TWENTY_MS, at=at)


def take_started_at(at: float) -> Take:
    return begin(heard(at))


def test_a_take_begins_with_the_stream_of_its_first_sound() -> None:
    assert begin(played(1.0)).stream is Stream.PLAYED


def test_a_take_starts_at_its_first_sound() -> None:
    assert begin(heard(1.0)).start == 1.0


def test_a_take_keeps_its_sounds_in_order() -> None:
    assert extend(begin(heard(1.0)), heard(1.02)).sounds == (heard(1.0), heard(1.02))


def test_a_take_lasts_until_its_last_sound() -> None:
    assert extend(begin(heard(1.0)), heard(1.3)).last == 1.3


def test_the_longest_gap_between_sounds_is_told() -> None:
    assert longest_gap(extend(extend(begin(heard(1.0)), heard(1.3)), heard(1.32))) == pytest.approx(0.3)


def test_a_take_of_one_sound_has_no_gap() -> None:
    assert longest_gap(begin(heard(1.0))) == 0.0


def test_a_take_is_over_after_a_long_silence() -> None:
    assert is_over(take_started_at(1.0), now=3.0, cut=CUT)


def test_a_take_goes_on_during_a_short_silence() -> None:
    assert not is_over(take_started_at(1.0), now=2.0, cut=CUT)


def test_a_take_goes_on_at_exactly_the_silence() -> None:
    assert not is_over(take_started_at(1.0), now=2.5, cut=CUT)


def test_a_take_longer_than_the_longest_is_over_even_without_silence() -> None:
    assert is_over(extend(take_started_at(1.0), heard(62.0)), now=62.0, cut=CUT)


def test_a_take_of_exactly_the_longest_goes_on() -> None:
    assert not is_over(extend(take_started_at(1.0), heard(61.0)), now=61.0, cut=CUT)


def test_a_first_sound_begins_a_take() -> None:
    assert advance((), heard(1.0), now=1.0, cut=CUT) == ((take_started_at(1.0),), ())


def test_a_pause_without_take_records_nothing() -> None:
    assert advance((), None, now=1.0, cut=CUT) == ((), ())


def test_a_sound_soon_after_extends_the_take_of_its_stream() -> None:
    assert advance((take_started_at(1.0),), heard(1.02), now=1.02, cut=CUT) == (
        (extend(take_started_at(1.0), heard(1.02)),),
        (),
    )


def test_a_sound_of_another_stream_begins_a_take_of_its_own() -> None:
    assert advance((take_started_at(1.0),), played(1.02), now=1.02, cut=CUT) == (
        (take_started_at(1.0), begin(played(1.02))),
        (),
    )


def test_a_sound_after_a_long_silence_finishes_the_take_and_begins_another() -> None:
    assert advance((take_started_at(1.0),), heard(5.0), now=5.0, cut=CUT) == (
        (take_started_at(5.0),),
        (take_started_at(1.0),),
    )


def test_a_long_pause_finishes_the_take() -> None:
    assert advance((take_started_at(1.0),), None, now=5.0, cut=CUT) == ((), (take_started_at(1.0),))


def test_a_long_pause_finishes_the_takes_of_every_stream() -> None:
    assert advance((take_started_at(1.0), begin(played(1.5))), None, now=5.0, cut=CUT) == (
        (),
        (take_started_at(1.0), begin(played(1.5))),
    )


def sound(at: float, pcm: bytes) -> Sound:
    return Sound(stream=Stream.HEARD, pcm=pcm, at=at)


def take_of(*sounds: Sound) -> Take:
    return reduce(extend, sounds[1:], begin(sounds[0]))


def test_sounds_that_follow_each_other_are_laid_end_to_end() -> None:
    assert laid(take_of(sound(1.0, b"\x01\x00" * 100), sound(1.01, b"\x02\x00" * 100)), rate=10000, jitter=0.0) == (
        b"\x01\x00" * 100 + b"\x02\x00" * 100
    )


def test_the_silence_between_two_sounds_is_laid_between_them() -> None:
    assert laid(take_of(sound(1.0, b"\x01\x00" * 100), sound(1.5, b"\x02\x00" * 100)), rate=10000, jitter=0.01) == (
        b"\x01\x00" * 100 + bytes(2 * 4900) + b"\x02\x00" * 100
    )


def test_a_sound_late_by_no_more_than_the_jitter_follows_the_previous_one() -> None:
    assert laid(take_of(sound(1.0, b"\x01\x00" * 100), sound(1.02, b"\x02\x00" * 100)), rate=10000, jitter=0.01) == (
        b"\x01\x00" * 100 + b"\x02\x00" * 100
    )


def test_sounds_that_arrive_together_are_laid_one_after_the_other() -> None:
    assert laid(take_of(sound(1.0, b"\x01\x00" * 100), sound(1.0, b"\x02\x00" * 100)), rate=10000, jitter=0.0) == (
        b"\x01\x00" * 100 + b"\x02\x00" * 100
    )


def test_a_take_is_filed_under_the_day_it_started() -> None:
    assert file_name(take_started_at(1.0), datetime(2026, 11, 10, 7, 5, 9, 120_000, tzinfo=UTC)).parent == PurePath(
        "2026-11-10"
    )


def test_a_take_is_named_after_the_time_it_started_to_the_millisecond_and_its_stream() -> None:
    assert (
        file_name(begin(played(1.0)), datetime(2026, 11, 10, 7, 5, 9, 120_900, tzinfo=UTC)).name
        == "070509.120-played.wav"
    )


DAYS = ("2026-11-28", "2026-11-30", "2026-11-29")


def test_the_days_beyond_those_kept_have_expired() -> None:
    assert expired(DAYS, kept=2) == ("2026-11-28",)


def test_no_day_has_expired_while_fewer_are_kept_than_allowed() -> None:
    assert expired(DAYS, kept=3) == ()


def test_no_day_expires_when_every_day_is_kept() -> None:
    assert expired(DAYS, kept=None) == ()


def test_a_folder_not_named_after_a_day_never_expires() -> None:
    assert expired(("notes", "2026-11-29", "2026-11-30"), kept=1) == ("2026-11-29",)
