from collections.abc import Callable
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.speaking.abilities.relay_tools.domain.ports import Capture, Speaker
from voice_bridge.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools


@dataclass(frozen=True)
class Captured:
    chunks: tuple[bytes, ...]

    async def __call__(self, hear: Callable[[bytes], None], /) -> None:
        for chunk in self.chunks:
            hear(chunk)


@dataclass
class RecordedSpeaker:
    played: list[bytes] = field(default_factory=list[bytes])

    def play(self, pcm: bytes) -> None:
        self.played.append(pcm)


async def played_by(capture: Capture, speaker: Speaker) -> None:
    await relay_tools(capture, speaker)


async def relayed(*chunks: bytes) -> list[bytes]:
    speaker = RecordedSpeaker()
    await played_by(Captured(chunks=chunks), speaker)
    return speaker.played


@pytest.mark.anyio
async def test_the_sound_captured_is_played() -> None:
    assert await relayed(b"\x01\x00", b"\x02\x00") == [b"\x01\x00", b"\x02\x00"]


@pytest.mark.anyio
async def test_silence_captured_is_not_played() -> None:
    assert await relayed(b"\x00\x00", b"\x02\x00") == [b"\x02\x00"]


@pytest.mark.anyio
async def test_a_sample_cut_between_two_chunks_is_played_whole() -> None:
    assert await relayed(b"\x01\x00\x02", b"\x00") == [b"\x01\x00", b"\x02\x00"]
