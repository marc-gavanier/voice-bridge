from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable
from voice_bridge.features.speaking.domain.ports import AudioSource, Decoder
from voice_bridge.features.speaking.implementation.audio_stream import AudioStream

RATE = 48000
RADIO = "https://listener:secret@icecast.example.org/radio.mp3?token=abc"


@dataclass
class RecordingDecoder:
    asked: list[tuple[str, int]] = field(default_factory=list)

    def __call__(self, location: str, rate: int, /) -> Iterator[bytes | AudioUnreadable]:
        self.asked.append((location, rate))
        return iter([b"\x01\x00", b"\x02\x00"])


def source(decoder: Decoder) -> AudioSource:
    return AudioStream(url=RADIO, decode=decoder, rate=RATE)


def picked(source: AudioSource) -> Audio:
    match source.pick():
        case AudioRefused(reason=reason):
            pytest.fail(reason)
        case audio:
            return audio


def test_the_stream_is_named_after_its_host_and_path_alone() -> None:
    assert picked(source(RecordingDecoder())).name == "icecast.example.org/radio.mp3"


def test_the_stream_gives_the_frames_of_its_decoder() -> None:
    assert list(picked(source(RecordingDecoder())).frames) == [b"\x01\x00", b"\x02\x00"]


def test_the_stream_is_decoded_from_its_address_at_the_rate_of_the_source() -> None:
    decoder = RecordingDecoder()
    _ = picked(source(decoder))
    assert decoder.asked == [(RADIO, RATE)]


def test_the_stream_is_live() -> None:
    assert picked(source(RecordingDecoder())).live


def test_a_stream_plays_no_file_asked() -> None:
    assert source(RecordingDecoder()).find("/music/hold.mp3") == AudioRefused(
        reason="icecast.example.org/radio.mp3 is a stream and plays no file: /music/hold.mp3"
    )
