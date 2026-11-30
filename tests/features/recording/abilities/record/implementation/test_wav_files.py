from datetime import UTC, datetime
from pathlib import Path

import anyio
import pytest

from voice_bridge.features.recording.abilities.record.domain.ports import Takes
from voice_bridge.features.recording.abilities.record.implementation.wav_files import WavFiles
from voice_bridge.features.recording.domain.take import Sound, Stream, Take, begin, extend, file_name
from voice_bridge.libraries.audio.wav import decode

TWENTY_MS = b"\x01\x00" * 960


def on_the_wall(at: float) -> datetime:
    return datetime.fromtimestamp(1_790_000_000 + at, tz=UTC)


pytestmark = pytest.mark.anyio


def heard(at: float) -> Sound:
    return Sound(stream=Stream.HEARD, pcm=TWENTY_MS, at=at)


def take_started_at(at: float) -> Take:
    return begin(heard(at))


async def kept_in(directory: Path, take: Take) -> Path:
    takes: Takes = WavFiles(directory=directory, rate=48000, jitter=0.06, wall=on_the_wall)
    await takes.keep(take)
    return directory / file_name(take, on_the_wall(take.start))


async def test_a_kept_take_is_a_wav_of_its_audio(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, take_started_at(1.0))
    assert decode(await anyio.Path(path).read_bytes(), rate=48000) == TWENTY_MS


async def test_a_kept_take_holds_the_silence_between_its_sounds(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, extend(take_started_at(1.0), heard(1.5)))
    assert decode(await anyio.Path(path).read_bytes(), rate=48000) == TWENTY_MS + bytes(2 * 23040) + TWENTY_MS


async def test_a_kept_take_is_filed_under_its_date_in_a_folder_made_for_it(tmp_path: Path) -> None:
    path = await kept_in(tmp_path / "recordings", take_started_at(1.0))
    assert await anyio.Path(path).exists()


async def test_a_kept_take_is_logged_with_its_length_and_longest_gap(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    path = await kept_in(tmp_path, extend(take_started_at(1.0), heard(1.25)))
    assert f"kept {path.name}: 0.3 s, longest gap 250 ms" in caplog.text
