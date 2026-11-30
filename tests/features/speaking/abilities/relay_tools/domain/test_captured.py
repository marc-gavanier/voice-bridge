from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import audible, whole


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
