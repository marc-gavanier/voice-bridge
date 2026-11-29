import math

from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import TOLD_EVERY, audible, telling, whole


def test_whole_samples_pass_unchanged() -> None:
    assert whole(b"", b"\x01\x00\x02\x00") == (b"\x01\x00\x02\x00", b"")


def test_the_half_of_a_sample_waits_for_the_next_chunk() -> None:
    assert whole(b"", b"\x01\x00\x02") == (b"\x01\x00", b"\x02")


def test_the_half_kept_completes_the_next_chunk() -> None:
    assert whole(b"\x02", b"\x00\x03\x00") == (b"\x02\x00\x03\x00", b"")


def test_silence_is_not_audible() -> None:
    assert not audible(b"\x00\x00\x00\x00")


def test_nothing_is_not_audible() -> None:
    assert not audible(b"")


def test_a_single_sound_is_audible() -> None:
    assert audible(b"\x00\x00\x01\x00")


def test_the_first_sound_is_told() -> None:
    assert telling(-math.inf, 0.0)


def test_a_sound_soon_after_the_one_told_is_not_told() -> None:
    assert not telling(1.0, 1.0 + TOLD_EVERY / 2)


def test_a_sound_once_the_one_told_is_old_enough_is_told() -> None:
    assert telling(1.0, 1.0 + TOLD_EVERY)
