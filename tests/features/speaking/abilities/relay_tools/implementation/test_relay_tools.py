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


@dataclass
class Tellings:
    told: list[float] = field(default_factory=list[float])

    def __call__(self, at: float, /) -> None:
        self.told.append(at)


@dataclass
class Ticking:
    now: float = 0.0
    step: float = 0.1

    def __call__(self) -> float:
        self.now += self.step
        return self.now


async def played_by(capture: Capture, speaker: Speaker, sounded: Tellings) -> None:
    await relay_tools(capture, speaker, sounded, Ticking())


async def relayed(*chunks: bytes) -> list[bytes]:
    speaker = RecordedSpeaker()
    await played_by(Captured(chunks=chunks), speaker, Tellings())
    return speaker.played


async def told(*chunks: bytes) -> list[float]:
    tellings = Tellings()
    await played_by(Captured(chunks=chunks), RecordedSpeaker(), tellings)
    return [round(at, 1) for at in tellings.told]


@pytest.mark.anyio
async def test_the_sound_captured_is_played() -> None:
    assert await relayed(b"\x01\x00", b"\x02\x00") == [b"\x01\x00", b"\x02\x00"]


@pytest.mark.anyio
async def test_silence_captured_is_not_played() -> None:
    assert await relayed(b"\x00\x00", b"\x02\x00") == [b"\x02\x00"]


@pytest.mark.anyio
async def test_a_sample_cut_between_two_chunks_is_played_whole() -> None:
    assert await relayed(b"\x01\x00\x02", b"\x00") == [b"\x01\x00", b"\x02\x00"]


@pytest.mark.anyio
async def test_the_first_sound_captured_is_told_with_its_moment() -> None:
    assert await told(b"\x01\x00") == [0.1]


@pytest.mark.anyio
async def test_silence_captured_is_not_told() -> None:
    assert await told(b"\x00\x00") == []


@pytest.mark.anyio
async def test_sounds_close_together_are_told_once_in_a_while() -> None:
    assert await told(b"\x01\x00", b"\x01\x00", b"\x01\x00", b"\x01\x00") == [0.1, 0.4]
