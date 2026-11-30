import logging
import math
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Final

import anyio
import pytest

from voice_bridge.configuration.reload import Loaded, read_settings
from voice_bridge.configuration.settings import Settings
from voice_bridge.entrypoints.hangup import reload_on

MUMBLE: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/voice-bridge/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""
SETTLE: Final = "[end_of_turn]\nsettle = 2.0\n"
LONGER_SETTLE: Final = "[end_of_turn]\nsettle = 3.0\n"
WHISPER: Final = '[speech_recognition.faster_whisper]\nmodel = "small"\n'
NO_ENVIRONMENT: dict[str, str] = {}


def written(path: Path, text: str) -> Path:
    _ = path.write_text(text + MUMBLE, encoding="utf-8")
    return path


def running_from(path: Path) -> Loaded:
    loaded = read_settings(written(path, ""))
    assert isinstance(loaded, Loaded)
    return loaded


async def hangups_after_writing(path: Path, *texts: str) -> AsyncIterator[None]:
    for text in texts:
        _ = written(path, text)
        yield None


async def retuned_after(path: Path, *texts: str, environ: dict[str, str]) -> list[Settings]:
    sent, received = anyio.create_memory_object_stream[Settings](math.inf)
    running = running_from(path)
    async with received:
        async with sent:
            await reload_on(hangups_after_writing(path, *texts), path, running, environ, sent.send)
        return [settings async for settings in received]


async def first_retuned(path: Path, *texts: str) -> Settings:
    return (await retuned_after(path, *texts, environ=NO_ENVIRONMENT))[0]


async def retunings(path: Path, *texts: str) -> int:
    return len(await retuned_after(path, *texts, environ=NO_ENVIRONMENT))


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO)
    return caplog


@pytest.mark.anyio
async def test_a_hangup_hands_the_reloaded_settings_over(tmp_path: Path) -> None:
    assert (await first_retuned(tmp_path / "config.toml", SETTLE)).end_of_turn.settle == 2.0


@pytest.mark.anyio
async def test_a_reload_that_applies_nothing_hands_nothing_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", WHISPER) == 0


@pytest.mark.anyio
async def test_an_invalid_file_hands_nothing_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", "[end_of_turn\n") == 0


@pytest.mark.anyio
async def test_the_next_reload_compares_with_the_settings_now_running(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", SETTLE, SETTLE) == 1


@pytest.mark.anyio
async def test_a_reload_after_an_invalid_file_still_applies_its_settings(tmp_path: Path) -> None:
    assert (await first_retuned(tmp_path / "config.toml", "[end_of_turn\n", SETTLE)).end_of_turn.settle == 2.0


@pytest.mark.anyio
async def test_each_reload_that_applies_a_change_hands_it_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", SETTLE, LONGER_SETTLE) == 2


async def logged_after(path: Path, *texts: str, environ: dict[str, str]) -> None:
    _ = await retuned_after(path, *texts, environ=environ)


@pytest.mark.anyio
async def test_the_settings_applied_are_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", SETTLE, environ=NO_ENVIRONMENT)
    assert "settings reloaded: applied end_of_turn.settle" in logs.text


@pytest.mark.anyio
async def test_the_settings_that_need_a_restart_are_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", WHISPER, environ=NO_ENVIRONMENT)
    assert "settings reloaded: a restart is needed for speech_recognition.faster_whisper.model" in logs.text


@pytest.mark.anyio
async def test_a_setting_the_environment_holds_is_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", SETTLE, environ={"VOICE_BRIDGE_END_OF_TURN__SETTLE": "1.0"})
    assert (
        "settings reloaded: end_of_turn.settle is set by VOICE_BRIDGE_END_OF_TURN__SETTLE, "
        "which wins over the file and keeps it until a restart"
    ) in logs.text


@pytest.mark.anyio
async def test_a_reload_that_changes_nothing_says_so(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", "", environ=NO_ENVIRONMENT)
    assert "settings reloaded: nothing changed" in logs.text


@pytest.mark.anyio
async def test_an_invalid_file_is_logged_with_its_reason(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", "[end_of_turn\n", environ=NO_ENVIRONMENT)
    assert "settings not reloaded, the running ones are kept: " in logs.text
