import os
import sys
from pathlib import Path
from typing import Final

import anyio
import pytest

from voice_bridge.features.control.abilities.serve_tools.domain.calls import Start
from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed
from voice_bridge.features.control.abilities.serve_tools.implementation.program_start import (
    ProgramStart,
    setsid_argv,
)
from voice_bridge.features.control.domain.action import ProgramLaunch

pytestmark = pytest.mark.anyio

SINK: Final = {"PULSE_SINK": "voice-bridge"}
SONG: Final = Start(action=ProgramLaunch(argv=("cvlc", "--control", "dbus")), targets=("/home/me/song.ogg",))


def program(path: Path, body: str) -> str:
    _ = path.write_text(f"#!{sys.executable}\nimport os, sys, pathlib, time\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def fifo(path: Path) -> Path:
    os.mkfifo(path)
    return path


def recording(directory: Path) -> str:
    record = fifo(directory / "record")
    written = f"pathlib.Path({str(record)!r}).write_text(repr([sys.argv[1:], os.environ.get('PULSE_SINK')]))"
    return program(directory / "player", written)


def started(player: str, *targets: str) -> Start:
    return Start(action=ProgramLaunch(argv=(player, "--control", "dbus")), targets=targets)


async def heard(path: Path) -> str:
    return await anyio.Path(path).read_text(encoding="utf-8")


def test_setsid_forks_the_declared_program_with_the_targets_after_its_arguments() -> None:
    assert setsid_argv("setsid", SONG) == ["setsid", "--fork", "cvlc", "--control", "dbus", "/home/me/song.ogg"]


async def test_a_declared_launch_runs_its_program_with_the_targets_after_its_arguments(tmp_path: Path) -> None:
    _ = await ProgramStart(timeout=5.0, environment=SINK).start(started(recording(tmp_path), "/home/me/song.ogg"))
    assert await heard(tmp_path / "record") == repr([["--control", "dbus", "/home/me/song.ogg"], "voice-bridge"])


async def test_a_declared_launch_is_told_no_output_when_none_is_given(tmp_path: Path) -> None:
    _ = await ProgramStart(timeout=5.0, environment={}).start(started(recording(tmp_path)))
    assert await heard(tmp_path / "record") == repr([["--control", "dbus"], None])


async def test_a_declared_launch_keeps_the_environment_of_the_bridge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VOICE_BRIDGE_TEST_DISPLAY", ":1")
    record = fifo(tmp_path / "display")
    written = f"pathlib.Path({str(record)!r}).write_text(os.environ['VOICE_BRIDGE_TEST_DISPLAY'])"
    _ = await ProgramStart(timeout=5.0, environment=SINK).start(started(program(tmp_path / "player", written)))
    assert await heard(record) == ":1"


async def test_a_declared_launch_is_done_without_waiting_for_its_program_to_end(tmp_path: Path) -> None:
    release = tmp_path / "release"
    player = program(tmp_path / "player", f"while not pathlib.Path({str(release)!r}).exists(): time.sleep(0.01)")
    with anyio.fail_after(5):
        outcome = await ProgramStart(timeout=5.0, environment=SINK).start(started(player))
    _ = release.write_text("", encoding="utf-8")
    assert outcome == Done(value=None)


async def test_a_declared_launch_whose_program_is_missing_says_so(tmp_path: Path) -> None:
    missing = str(tmp_path / "absent")
    assert await ProgramStart(timeout=5.0, environment=SINK).start(started(missing)) == Failed(
        reason=f"{missing} is not installed"
    )


async def test_a_missing_setsid_says_so(tmp_path: Path) -> None:
    absent = str(tmp_path / "absent")
    outcome = await ProgramStart(timeout=5.0, environment=SINK, program=absent).start(started(recording(tmp_path)))
    assert outcome == Failed(reason=f"setsid cannot be run: [Errno 2] No such file or directory: '{absent}'")


async def test_a_setsid_that_fails_gives_its_exit_code(tmp_path: Path) -> None:
    setsid = program(tmp_path / "setsid", "sys.exit(3)")
    outcome = await ProgramStart(timeout=5.0, environment=SINK, program=setsid).start(started(recording(tmp_path)))
    assert outcome == Failed(reason="setsid ended with code 3")


async def test_a_setsid_that_never_ends_fails_in_time(tmp_path: Path) -> None:
    setsid = program(tmp_path / "setsid", "time.sleep(30)")
    outcome = await ProgramStart(timeout=0.2, environment=SINK, program=setsid).start(started(recording(tmp_path)))
    assert outcome == Failed(reason="setsid did not answer in time")
