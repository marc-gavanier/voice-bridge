from voice_bridge.features.hearing.abilities.listen.domain.reference import (
    NOTHING_PLAYED,
    Alignment,
    Piece,
    Timeline,
    heard,
    laid,
    played,
)

RATE = 48000
ALIGNMENT = Alignment(rate=RATE, delay=0.5, jitter=0.06, history=0.0)
TEN_MS = 480
PLAYED = b"\x01\x00" * TEN_MS
HEARD = b"\x02\x00" * TEN_MS


def played_at(*moments: float) -> Timeline:
    return played_each(NOTHING_PLAYED, moments)


def played_each(timeline: Timeline, moments: tuple[float, ...]) -> Timeline:
    if not moments:
        return timeline
    return played_each(played(timeline, PLAYED, moments[0], ALIGNMENT), moments[1:])


def starts(timeline: Timeline) -> tuple[int, ...]:
    return tuple(piece.start for piece in timeline.played)


def test_a_piece_ends_after_its_samples() -> None:
    assert Piece(start=100, pcm=b"\x00\x00" * 3).end == 103


def test_the_first_sound_is_laid_at_its_moment() -> None:
    assert laid(None, 500, 10) == 500


def test_a_sound_late_by_the_jitter_follows_the_previous_one() -> None:
    assert laid(490, 500, 10) == 490


def test_a_sound_later_than_the_jitter_is_laid_at_its_moment() -> None:
    assert laid(489, 500, 10) == 500


def test_a_sound_early_follows_the_previous_one() -> None:
    assert laid(520, 500, 10) == 520


def test_a_sound_played_is_laid_on_the_clock_at_the_rate() -> None:
    assert starts(played_at(2.0)) == (96000,)


def test_a_sound_played_ends_where_the_next_one_follows() -> None:
    assert played_at(2.0).played_end == 96000 + TEN_MS


def test_playing_leaves_what_was_heard() -> None:
    assert played(heard(NOTHING_PLAYED, HEARD, 3.0, ALIGNMENT)[0], PLAYED, 3.0, ALIGNMENT).heard_end == 144480


def test_a_sound_played_exactly_the_delay_and_the_jitter_after_another_ends_forgets_it() -> None:
    assert starts(played_at(2.0, 2.57)) == (123360,)


def test_a_sound_played_just_before_the_delay_and_the_jitter_after_another_ends_keeps_it() -> None:
    assert starts(played_at(2.0, 2.5699)) == (96000, 123355)


def test_a_sound_heard_ends_where_the_next_one_follows() -> None:
    assert heard(NOTHING_PLAYED, HEARD, 3.0, ALIGNMENT)[0].heard_end == 144000 + TEN_MS


def test_hearing_leaves_where_the_next_sound_played_follows() -> None:
    assert heard(played_at(2.0), HEARD, 3.0, ALIGNMENT)[0].played_end == 96000 + TEN_MS


def test_a_sound_heard_whose_reference_ends_where_a_played_one_ends_forgets_it() -> None:
    assert heard(played_at(2.0), HEARD, 2.5, ALIGNMENT)[0].played == ()


def test_a_sound_heard_whose_reference_ends_just_before_a_played_one_ends_keeps_it() -> None:
    assert starts(heard(played_at(2.0), HEARD, 2.4999, ALIGNMENT)[0]) == (96000,)


def test_a_sound_heard_gets_the_sound_played_the_delay_before() -> None:
    assert heard(played_at(2.0), HEARD, 2.5, ALIGNMENT)[1] == PLAYED


def test_the_reference_is_as_long_as_the_sound_heard() -> None:
    assert len(heard(NOTHING_PLAYED, HEARD * 3, 2.5, ALIGNMENT)[1]) == len(HEARD) * 3


def test_a_sound_heard_over_a_sound_played_in_the_middle_gets_it_between_silences() -> None:
    reference = heard(played_at(2.0), HEARD * 3, 2.49, ALIGNMENT)[1]
    assert reference == bytes(len(HEARD)) + PLAYED + bytes(len(HEARD))
