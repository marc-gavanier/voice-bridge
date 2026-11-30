import math
from dataclasses import dataclass, field

import anyio
import pytest

from voice_bridge.features.recording.abilities.record.domain.ports import Audio
from voice_bridge.features.recording.abilities.record.implementation.record import Recorder, Tap, record
from voice_bridge.features.recording.domain.take import Cut, Sound, Stream, Take, begin, extend

pytestmark = pytest.mark.anyio

TWENTY_MS = b"\x01\x00" * 960
CUT = Cut(silence=1.5, longest=60.0)


@dataclass
class KeptTakes:
    kept: list[Take] = field(default_factory=list)
    first: anyio.Event = field(default_factory=anyio.Event)

    async def keep(self, take: Take, /) -> None:
        self.kept.append(take)
        self.first.set()


@dataclass(frozen=True, slots=True, kw_only=True)
class Frame:
    pcm: bytes
    at: float


def heard(at: float) -> Sound:
    return Sound(stream=Stream.HEARD, pcm=TWENTY_MS, at=at)


def clock_at(now: float) -> float:
    return now


async def recorded_until_the_end(*sounds: Sound, now: float) -> list[Take]:
    takes = KeptTakes()
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](math.inf)
    async with sounds_in:
        for sound in sounds:
            await sounds_in.send(sound)
    async with sounds_out:
        await record(Recorder(takes=takes, cut=CUT, patience=0.01), sounds_out, lambda: clock_at(now))
    return takes.kept


async def recorded_until_a_pause(sound: Sound, now: float) -> list[Take]:
    takes = KeptTakes()
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](math.inf)
    async with sounds_in, sounds_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(record, Recorder(takes=takes, cut=CUT, patience=0.01), sounds_out, lambda: clock_at(now))
        await sounds_in.send(sound)
        with anyio.fail_after(5):
            await takes.first.wait()
        tasks.cancel_scope.cancel()
    return takes.kept


async def recorded_until_cancelled(*sounds: Sound) -> list[Take]:
    takes = KeptTakes()
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](0)
    async with sounds_in, sounds_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(record, Recorder(takes=takes, cut=CUT, patience=10.0), sounds_out, lambda: clock_at(1.0))
        for sound in sounds:
            await sounds_in.send(sound)
        tasks.cancel_scope.cancel()
    return takes.kept


async def test_a_take_is_kept_when_the_next_one_of_its_stream_begins() -> None:
    assert (await recorded_until_the_end(heard(1.0), heard(5.0), now=5.0))[0] == begin(heard(1.0))


async def test_the_takes_still_open_are_kept_when_the_sounds_end() -> None:
    assert await recorded_until_the_end(heard(1.0), heard(1.02), now=1.02) == [extend(begin(heard(1.0)), heard(1.02))]


async def test_a_take_is_kept_after_a_pause_longer_than_the_silence() -> None:
    assert await recorded_until_a_pause(heard(1.0), now=5.0) == [begin(heard(1.0))]


async def test_the_takes_still_open_are_kept_when_the_recording_is_cancelled() -> None:
    assert (await recorded_until_cancelled(heard(1.0), heard(1.02)))[0].sounds[0] == heard(1.0)


async def tapped(stream: Stream, audio: Audio) -> Sound:
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](math.inf)
    async with sounds_in, sounds_out:
        Tap(stream=stream, sounds=sounds_in)(audio)
        return sounds_out.receive_nowait()


async def test_a_tap_sends_the_audio_it_is_given_as_a_sound_of_its_stream() -> None:
    assert await tapped(Stream.PLAYED, Frame(pcm=TWENTY_MS, at=2.5)) == Sound(
        stream=Stream.PLAYED, pcm=TWENTY_MS, at=2.5
    )
