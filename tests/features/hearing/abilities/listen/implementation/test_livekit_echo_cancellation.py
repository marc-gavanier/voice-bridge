import wave
from pathlib import Path

from voice_bridge.features.hearing.abilities.listen.implementation.livekit_echo_cancellation import (
    LiveKitEchoCancellation,
)
from voice_bridge.libraries.audio.pcm import level, scaled

RATE = 48000
TWENTY_MS = 960 * 2
SPEECH = Path(__file__).parents[5] / "fixtures" / "speech.wav"


def speech() -> bytes:
    with wave.open(str(SPEECH), "rb") as recording:
        return recording.readframes(recording.getnframes())


def frames(pcm: bytes) -> list[bytes]:
    return [pcm[start : start + TWENTY_MS] for start in range(0, len(pcm) - TWENTY_MS + 1, TWENTY_MS)]


def cancelled(canceller: LiveKitEchoCancellation, heard: bytes, reference: bytes) -> bytes:
    return b"".join(canceller(each, back) for each, back in zip(frames(heard), frames(reference), strict=True))


def canceller() -> LiveKitEchoCancellation:
    return LiveKitEchoCancellation(rate=RATE, stream_delay=0.02)


def echo_left() -> tuple[float, float]:
    played = speech() * 2
    heard = (bytes(TWENTY_MS) + scaled(played, 0.5))[: len(played)]
    after = cancelled(canceller(), heard, played)
    last_second = -RATE * 2
    return level(heard[last_second:]), level(after[last_second:])


def test_a_sound_heard_comes_back_as_long() -> None:
    assert len(canceller()(speech()[:TWENTY_MS], bytes(TWENTY_MS))) == TWENTY_MS


def test_a_sound_shorter_than_a_block_comes_back_as_long() -> None:
    assert len(canceller()(speech()[:1440], bytes(1440))) == 1440


def test_the_echo_of_what_was_played_is_taken_out() -> None:
    before, after = echo_left()
    assert after < before / 100
