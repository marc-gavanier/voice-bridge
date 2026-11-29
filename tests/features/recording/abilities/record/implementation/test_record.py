from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.recording.abilities.record.domain.ports import Sound
from voice_bridge.features.recording.abilities.record.implementation.record import Recorder, record
from voice_bridge.features.recording.domain.take import Heard, Take, begin

TWENTY_MS = b"\x01\x00" * 960


@dataclass(frozen=True, slots=True, kw_only=True)
class Received:
    pcm: bytes
    at: float
    frame_number: int


@dataclass
class KeptTakes:
    kept: list[Take] = field(default_factory=list)

    async def keep(self, take: Take, /) -> None:
        self.kept.append(take)


def packet(at: float) -> Received:
    return Received(pcm=TWENTY_MS, at=at, frame_number=round(at * 100))


def heard(at: float) -> Heard:
    return Heard(pcm=TWENTY_MS, at=at, frame_number=round(at * 100), duration=0.02)


def take_started_at(at: float) -> Take:
    return begin(heard(at))


async def two_takes() -> AsyncIterator[Sound | None]:
    yield packet(1.0)
    yield packet(5.0)
    yield None


async def recorded() -> list[Take]:
    takes = KeptTakes()
    times = iter([1.0, 5.0, 10.0])
    await record(Recorder(takes=takes, rate=48000), two_takes(), clock=lambda: next(times))
    return takes.kept


@pytest.mark.anyio
async def test_recording_keeps_a_take_when_the_next_one_begins() -> None:
    assert (await recorded())[0] == take_started_at(1.0)


@pytest.mark.anyio
async def test_recording_keeps_the_last_take_after_a_long_pause() -> None:
    assert (await recorded())[1] == take_started_at(5.0)


@pytest.mark.anyio
async def test_recording_keeps_each_take_once() -> None:
    assert len(await recorded()) == 2
