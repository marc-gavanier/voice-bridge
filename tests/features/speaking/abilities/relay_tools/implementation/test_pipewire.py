import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import anyio
import pytest

from voice_bridge.features.speaking.abilities.relay_tools.implementation.pipewire import PipeWireCapture

RATE = 48000


@dataclass
class Heard:
    chunks: list[bytes] = field(default_factory=list[bytes])
    received: anyio.Event = field(default_factory=anyio.Event)

    def __call__(self, chunk: bytes) -> None:
        self.chunks.append(chunk)
        self.received.set()


def capture(program: str = "pw-record", target: str | None = None, grace: float = 1.0) -> PipeWireCapture:
    return PipeWireCapture(
        program=program,
        rate=RATE,
        sink="voice-bridge",
        description="Voice bridge",
        target=target,
        latency="20ms",
        grace=grace,
    )


def program(directory: Path, script: str) -> str:
    path = directory / "pw-record"
    _ = path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def properties(command: tuple[str, ...]) -> object:
    return cast("object", json.loads(command[command.index("-P") + 1]))


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def pid_after_cancelling(directory: Path, script: str, grace: float) -> int:
    heard = Heard()
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(capture(program(directory, script), grace=grace), heard)
        await heard.received.wait()
        tasks.cancel_scope.cancel()
    return int((directory / "pid").read_text(encoding="utf-8"))


def test_the_capture_records_mono_samples_of_16_bits_at_the_rate_of_the_call() -> None:
    assert capture().command()[:9] == (
        "pw-record",
        "--rate",
        "48000",
        "--channels",
        "1",
        "--format",
        "s16",
        "--latency",
        "20ms",
    )


def test_the_capture_writes_to_its_standard_output() -> None:
    assert capture().command()[-1] == "-"


def test_without_a_target_the_capture_is_an_output_of_its_own() -> None:
    assert properties(capture().command()) == {
        "media.class": "Audio/Sink",
        "node.name": "voice-bridge",
        "node.description": "Voice bridge",
        "priority.session": 1,
        "priority.driver": 1,
    }


def test_with_a_target_the_capture_listens_to_that_output() -> None:
    command = capture(target="alsa_output.usb")
    assert command.command()[command.command().index("--target") + 1] == "alsa_output.usb"


def test_with_a_target_the_capture_takes_what_the_output_plays() -> None:
    assert properties(capture(target="alsa_output.usb").command()) == {
        "stream.capture.sink": True,
        "node.description": "Voice bridge",
    }


@pytest.mark.anyio
async def test_what_the_capture_writes_is_heard(tmp_path: Path) -> None:
    heard = Heard()
    await capture(program(tmp_path, r"printf '\001\002\003'"))(heard)
    assert b"".join(heard.chunks) == b"\x01\x02\x03"


@pytest.mark.anyio
async def test_a_capture_that_ends_by_itself_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await capture(program(tmp_path, "echo 'no target' >&2; exit 3"))(Heard())
    assert "the capture of the tools' sound ended with code 3: no target" in caplog.text


@pytest.mark.anyio
async def test_a_missing_capture_program_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await capture(str(tmp_path / "missing"))(Heard())
    assert "the tools' sound cannot be captured" in caplog.text


@pytest.mark.anyio
async def test_the_capture_ends_with_the_bridge(tmp_path: Path) -> None:
    script = "echo $$ > pid; printf '\\001\\002'; exec sleep 60"
    pid = await pid_after_cancelling(tmp_path, f"cd {tmp_path}; {script}", grace=1.0)
    assert not is_running(pid)


@pytest.mark.anyio
async def test_a_capture_that_ignores_the_request_to_end_is_killed(tmp_path: Path) -> None:
    script = "trap '' TERM; echo $$ > pid; printf '\\001\\002'; while true; do sleep 0.05; done"
    pid = await pid_after_cancelling(tmp_path, f"cd {tmp_path}; {script}", grace=0.1)
    assert not is_running(pid)
