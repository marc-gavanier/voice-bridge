import sys
from pathlib import Path
from typing import Final

import pytest

from voice_bridge.features.control.abilities.serve_tools.domain.calls import Launch
from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed
from voice_bridge.features.control.abilities.serve_tools.implementation.gio_launch import GioLaunch, gio_argv
from voice_bridge.features.control.domain.action import DesktopLaunch

pytestmark = pytest.mark.anyio

ENTRY: Final = "/usr/share/applications/vlc.desktop"
SONG: Final = Launch(action=DesktopLaunch(entry=ENTRY, targets="uris"), targets=("/home/me/song.ogg",))


def program(directory: Path, body: str) -> str:
    path = directory / "gio"
    _ = path.write_text(f"#!{sys.executable}\nimport sys, pathlib, time\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def test_gio_launches_the_entry_with_its_targets_and_nothing_else() -> None:
    assert gio_argv("gio", SONG) == ["gio", "launch", ENTRY, "/home/me/song.ogg"]


async def test_a_launch_runs_gio_with_its_arguments(tmp_path: Path) -> None:
    record = tmp_path / "argv"
    gio = program(tmp_path, f"pathlib.Path({str(record)!r}).write_text(repr(sys.argv[1:]))")
    _ = await GioLaunch(environment={}, timeout=5.0, program=gio).launch(SONG)
    assert record.read_text(encoding="utf-8") == repr(["launch", ENTRY, "/home/me/song.ogg"])


async def test_a_launch_tells_gio_the_output_of_the_bridge(tmp_path: Path) -> None:
    record = tmp_path / "sink"
    gio = program(tmp_path, f"import os; pathlib.Path({str(record)!r}).write_text(os.environ['PULSE_SINK'])")
    _ = await GioLaunch(timeout=5.0, program=gio, environment={"PULSE_SINK": "voice-bridge"}).launch(SONG)
    assert record.read_text(encoding="utf-8") == "voice-bridge"


async def test_a_launch_keeps_the_environment_of_the_bridge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOICE_BRIDGE_TEST_DISPLAY", ":1")
    record = tmp_path / "display"
    gio = program(
        tmp_path, f"import os; pathlib.Path({str(record)!r}).write_text(os.environ['VOICE_BRIDGE_TEST_DISPLAY'])"
    )
    _ = await GioLaunch(timeout=5.0, program=gio, environment={"PULSE_SINK": "voice-bridge"}).launch(SONG)
    assert record.read_text(encoding="utf-8") == ":1"


async def test_a_launch_that_succeeds_is_done(tmp_path: Path) -> None:
    assert await GioLaunch(environment={}, timeout=5.0, program=program(tmp_path, "print('noise')")).launch(
        SONG
    ) == Done(value=None)


async def test_a_launch_is_done_once_gio_ends_while_the_application_it_started_keeps_its_error_stream(
    tmp_path: Path,
) -> None:
    gio = program(
        tmp_path, "import subprocess; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])"
    )
    assert await GioLaunch(environment={}, timeout=2.0, program=gio).launch(SONG) == Done(value=None)


async def test_a_launch_gio_refuses_says_what_gio_said(tmp_path: Path) -> None:
    gio = program(tmp_path, "sys.stderr.write('gio: file not found\\n'); sys.exit(1)")
    assert await GioLaunch(environment={}, timeout=5.0, program=gio).launch(SONG) == Failed(
        reason="gio: file not found"
    )


async def test_a_launch_failing_silently_gives_gios_exit_code(tmp_path: Path) -> None:
    gio = program(tmp_path, "sys.exit(2)")
    assert await GioLaunch(environment={}, timeout=5.0, program=gio).launch(SONG) == Failed(
        reason="gio launch ended with code 2"
    )


async def test_a_gio_that_never_ends_fails_in_time(tmp_path: Path) -> None:
    gio = program(tmp_path, "time.sleep(30)")
    assert await GioLaunch(environment={}, timeout=0.2, program=gio).launch(SONG) == Failed(
        reason="gio did not answer in time"
    )


async def test_a_missing_gio_says_so(tmp_path: Path) -> None:
    outcome = await GioLaunch(environment={}, timeout=5.0, program=str(tmp_path / "absent")).launch(SONG)
    assert outcome == Failed(reason=f"gio cannot be run: [Errno 2] No such file or directory: '{tmp_path / 'absent'}'")
