from pathlib import Path

import anyio
import pytest

from voice_bridge.features.recording.abilities.record.domain.ports import Takes
from voice_bridge.features.recording.abilities.record.implementation.wav_files import WavFiles
from voice_bridge.features.recording.domain.take import Heard, Take, begin, file_name
from voice_bridge.libraries.audio.wav import decode

TWENTY_MS = b"\x01\x00" * 960

pytestmark = pytest.mark.anyio


def take_started_at(at: float) -> Take:
    return begin(Heard(pcm=TWENTY_MS, at=at, frame_number=round(at * 100), duration=0.02))


async def kept_in(directory: Path, take: Take) -> Path:
    takes: Takes = WavFiles(directory=directory, rate=48000)
    await takes.keep(take)
    return directory / file_name(take)


async def test_a_kept_take_is_a_wav_of_its_audio(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, take_started_at(1.0))
    assert decode(await anyio.Path(path).read_bytes(), rate=48000) == TWENTY_MS


async def test_a_kept_take_is_filed_under_its_date_in_a_folder_made_for_it(tmp_path: Path) -> None:
    path = await kept_in(tmp_path / "recordings", take_started_at(1.0))
    assert await anyio.Path(path).exists()


async def test_a_kept_take_is_logged_with_its_summary(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    path = await kept_in(tmp_path, take_started_at(1.0))
    assert f"{path.name}: 0.0s, 1 packets" in caplog.text
