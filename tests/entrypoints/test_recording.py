from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import anyio
import pytest

from voice_bridge.configuration.settings import (
    FilesRecordingSettings,
    NoRecordingSettings,
    RecordingFilesSettings,
    RecordingSettings,
)
from voice_bridge.entrypoints.recording import Recording, Unrecorded, chosen_recording, wall_clock
from voice_bridge.features.recording.abilities.record.implementation.wav_files import WavFiles
from voice_bridge.features.recording.domain.take import Sound, Stream
from voice_bridge.features.speaking.abilities.mix.domain.played import Played
from voice_bridge.features.transport.abilities.carry.domain.received import Frame

pytestmark = pytest.mark.anyio

TWENTY_MS = b"\x01\x00" * 960
STARTED = datetime.fromtimestamp(1_790_000_000.0, tz=UTC).astimezone()
FRAME = Frame(pcm=TWENTY_MS, at=2.5, frame_number=0, last=False)
PLAYED = Played(pcm=TWENTY_MS, at=3.0)


def unmoving() -> float:
    return 2.5


def on_the_wall() -> float:
    return 1_790_000_000.0


def chosen(settings: RecordingSettings) -> Recording | Unrecorded:
    return chosen_recording(settings, rate=48000, clock=unmoving, now=on_the_wall)


def files(directory: Path, *, heard: bool, played: bool) -> FilesRecordingSettings:
    return FilesRecordingSettings(files=RecordingFilesSettings(directory=directory, heard=heard, played=played))


def recording_of(settings: RecordingSettings) -> Recording:
    recording = chosen(settings)
    assert isinstance(recording, Recording)
    return recording


async def wav_files_of(settings: RecordingSettings) -> WavFiles:
    async with recording_of(settings) as recording:
        takes = recording.recorder.takes
    assert isinstance(takes, WavFiles)
    return takes


@dataclass
class Received:
    frames: list[Frame] = field(default_factory=list)

    async def __call__(self, frame: Frame) -> None:
        self.frames.append(frame)


async def tapped(settings: RecordingSettings) -> tuple[list[Frame], list[Sound]]:
    received = Received()
    async with recording_of(settings) as recording:
        await recording.heard(received)(FRAME)
        recording.played(PLAYED)
        await recording.sounds_in.aclose()
        return received.frames, [sound async for sound in recording.sounds_out]


async def recorded_files(tmp_path: Path) -> list[str]:
    async with recording_of(files(tmp_path, heard=True, played=True)) as recording:
        await recording.heard(Received())(FRAME)
        await recording.sounds_in.aclose()
        await recording.keep()
    return sorted([path.name async for path in anyio.Path(tmp_path).rglob("*.wav")])


async def unrecorded_frames() -> list[Frame]:
    received = Received()
    async with Unrecorded() as unrecorded:
        await unrecorded.heard(received)(FRAME)
        await unrecorded.keep()
    return received.frames


def test_nothing_is_plugged_in_when_the_settings_record_nothing() -> None:
    assert chosen(NoRecordingSettings()) == Unrecorded()


async def test_the_files_adapter_writes_under_the_directory_of_the_settings(tmp_path: Path) -> None:
    assert (await wav_files_of(files(tmp_path, heard=True, played=True))).directory == tmp_path


async def test_the_files_keep_the_days_of_the_retention(tmp_path: Path) -> None:
    assert (await wav_files_of(files(tmp_path, heard=True, played=True))).kept == 7


async def test_the_files_kept_forever_have_no_day_deleted(tmp_path: Path) -> None:
    settings = FilesRecordingSettings(retention="forever", files=RecordingFilesSettings(directory=tmp_path))
    assert (await wav_files_of(settings)).kept is None


async def test_the_files_are_written_at_the_rate_of_the_transport(tmp_path: Path) -> None:
    assert (await wav_files_of(files(tmp_path, heard=True, played=True))).rate == 48000


async def test_the_files_are_named_on_the_wall_clock(tmp_path: Path) -> None:
    assert (await wav_files_of(files(tmp_path, heard=True, played=True))).wall(3.5) == datetime.fromtimestamp(
        1_790_000_001.0, tz=UTC
    ).astimezone()


async def test_a_frame_heard_still_goes_where_it_is_heard(tmp_path: Path) -> None:
    assert (await tapped(files(tmp_path, heard=True, played=True)))[0] == [FRAME]


async def test_what_the_bridge_hears_and_plays_is_sent_to_the_recording(tmp_path: Path) -> None:
    assert (await tapped(files(tmp_path, heard=True, played=True)))[1] == [
        Sound(stream=Stream.HEARD, pcm=TWENTY_MS, at=2.5),
        Sound(stream=Stream.PLAYED, pcm=TWENTY_MS, at=3.0),
    ]


async def test_only_what_the_bridge_plays_is_sent_when_the_settings_leave_out_what_it_hears(tmp_path: Path) -> None:
    assert (await tapped(files(tmp_path, heard=False, played=True)))[1] == [
        Sound(stream=Stream.PLAYED, pcm=TWENTY_MS, at=3.0)
    ]


async def test_only_what_the_bridge_hears_is_sent_when_the_settings_leave_out_what_it_plays(tmp_path: Path) -> None:
    assert (await tapped(files(tmp_path, heard=True, played=False)))[1] == [
        Sound(stream=Stream.HEARD, pcm=TWENTY_MS, at=2.5)
    ]


async def test_a_frame_still_goes_where_it_is_heard_when_the_settings_leave_it_out(tmp_path: Path) -> None:
    assert (await tapped(files(tmp_path, heard=False, played=False)))[0] == [FRAME]


async def test_the_recording_keeps_what_it_was_sent_in_files(tmp_path: Path) -> None:
    assert await recorded_files(tmp_path) == [f"{STARTED:%H%M%S}.000-heard.wav"]


async def test_without_a_recording_the_frames_go_straight_where_they_are_heard() -> None:
    assert await unrecorded_frames() == [FRAME]


def test_without_a_recording_what_the_bridge_plays_is_kept_nowhere() -> None:
    assert Unrecorded().played(PLAYED) is None


def test_the_wall_clock_shifts_the_bridges_clock_to_the_time_of_day() -> None:
    assert (
        wall_clock(lambda: 100.0, lambda: 1_790_000_000.0)(101.5)
        == datetime.fromtimestamp(1_790_000_001.5, tz=UTC).astimezone()
    )


async def recorder_of(settings: RecordingSettings) -> tuple[float, float, float]:
    async with recording_of(settings) as recording:
        recorder = recording.recorder
    return recorder.cut.silence, recorder.cut.longest, recorder.patience


async def test_the_takes_are_cut_as_the_settings_ask(tmp_path: Path) -> None:
    settings = FilesRecordingSettings(
        silence=2.0, longest=60.0, patience=0.25, files=RecordingFilesSettings(directory=tmp_path)
    )
    assert await recorder_of(settings) == (2.0, 60.0, 0.25)


async def test_the_files_tolerate_the_jitter_the_settings_ask(tmp_path: Path) -> None:
    settings = FilesRecordingSettings(jitter=0.02, files=RecordingFilesSettings(directory=tmp_path))
    assert (await wav_files_of(settings)).jitter == 0.02
