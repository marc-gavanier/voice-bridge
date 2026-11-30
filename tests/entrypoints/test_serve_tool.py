import io
import json
import os
import sys
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from dbus_fast.aio import MessageBus
from mcp import Client, types

from voice_bridge.configuration.settings import (
    NoToolSoundSettings,
    PipeWireSettings,
    PipeWireToolSoundSettings,
)
from voice_bridge.entrypoints.authorize import main as authorize
from voice_bridge.entrypoints.serve_tool import main, server_for, sound_output

TRANSPORT: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/voice-bridge/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""
PLAYER: Final = """<node name="/Player_Interface">
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="PlayPause"/>
    <property name="Volume" type="d" access="readwrite"/>
  </interface>
</node>
"""
ENTRY: Final = "[Desktop Entry]\nType=Application\nName=VLC media player\nExec=vlc %U\n"
HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude", "version": "0"}},
}


def configured(home: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    spec = home / "org.mpris.MediaPlayer2.Player.xml"
    _ = spec.write_text(PLAYER, encoding="utf-8")
    applications = home / "data" / "applications"
    applications.mkdir(parents=True)
    _ = (applications / "vlc.desktop").write_text(ENTRY, encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(home / "none"))
    tool = (
        '[[tools]]\nalias = "VLC"\ndbus = "org.mpris.MediaPlayer2.vlc"\ndbus_path = "/org/mpris/MediaPlayer2"\n'
        f'dbus_description = ["{spec}"]\ndesktop = "vlc"\n'
    )
    config = home / "config.toml"
    _ = config.write_text(f'{TRANSPORT}\n{tool}\n[command_sheets]\ndirectory = "{home / "sheets"}"\n', encoding="utf-8")
    return ["--config", str(config)]


def chosen(arguments: list[str], answer: str) -> list[str]:
    authorize(arguments, answers=io.StringIO(answer))
    return [*arguments, "--alias", "VLC"]


async def _listed(arguments: list[str]) -> list[str]:
    async with Client(server_for(arguments)) as client:
        return [tool.name for tool in (await client.list_tools()).tools]


def served(arguments: list[str]) -> list[str]:
    return anyio.run(_listed, arguments)


def test_an_accepted_tool_serves_its_sheet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(chosen(configured(tmp_path, monkeypatch), "y\n")) == [
        "org.mpris.MediaPlayer2.Player.PlayPause",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "org.mpris.MediaPlayer2.Player.Volume.Set",
        "launch",
    ]


def test_a_refused_tool_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(chosen(configured(tmp_path, monkeypatch), "n\n")) == []


def test_a_tool_never_chosen_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served([*configured(tmp_path, monkeypatch), "--alias", "VLC"]) == []


def without_sheet(arguments: list[str], home: Path) -> list[str]:
    (home / "sheets" / "VLC.json").unlink()
    return arguments


def test_an_accepted_tool_whose_sheet_is_gone_serves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert served(without_sheet(chosen(configured(tmp_path, monkeypatch), "y\n"), tmp_path)) == []


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit, match=r"not declared in \[\[tools\]\]: ghost"):
        _ = server_for([*configured(tmp_path, monkeypatch), "--alias", "ghost"])


def test_a_tool_without_a_dbus_name_is_not_served(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    _ = config.write_text(f'{TRANSPORT}\n[[tools]]\nalias = "grep"\ncommand = "grep"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="grep has no dbus name"):
        _ = server_for(["--config", str(config), "--alias", "grep"])


def named_over_stdio(arguments: list[str]) -> str:
    written = io.StringIO()
    main(
        arguments,
        stdin=anyio.wrap_file(io.StringIO(f"{json.dumps(HANDSHAKE)}\n")),
        stdout=anyio.wrap_file(written),
    )
    answer = cast("dict[str, dict[str, dict[str, str]]]", json.loads(written.getvalue().splitlines()[0]))
    return answer["result"]["serverInfo"]["name"]


def test_the_service_answers_on_stdio_named_after_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert named_over_stdio(chosen(configured(tmp_path, monkeypatch), "y\n")) == "VLC"


def test_a_launched_tool_plays_to_the_output_the_bridge_creates() -> None:
    assert sound_output(PipeWireToolSoundSettings()) == "voice-bridge"


def test_a_launched_tool_plays_to_the_output_whose_sound_the_bridge_takes() -> None:
    target = PipeWireToolSoundSettings(pipewire=PipeWireSettings(target="alsa_output.usb"))
    assert sound_output(target) == "alsa_output.usb"


def test_a_launched_tool_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert sound_output(NoToolSoundSettings()) is None


def launched(home: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    spec = home / "org.mpris.MediaPlayer2.Player.xml"
    _ = spec.write_text(PLAYER, encoding="utf-8")
    programs = home / "bin"
    programs.mkdir()
    player = programs / "fake-player"
    record = home / "record"
    os.mkfifo(record)
    written = f"pathlib.Path({str(record)!r}).write_text(repr([sys.argv[1:], os.environ.get('PULSE_SINK')]))"
    _ = player.write_text(f"#!{sys.executable}\nimport os, sys, pathlib\n{written}\n", encoding="utf-8")
    player.chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:{os.environ['PATH']}")
    tool = (
        '[[tools]]\nalias = "VLC"\ndbus = "org.mpris.MediaPlayer2.vlc"\ndbus_path = "/org/mpris/MediaPlayer2"\n'
        f'dbus_description = ["{spec}"]\nlaunch = ["fake-player", "--control", "dbus"]\n'
    )
    config = home / "config.toml"
    sheets = f'[command_sheets]\ndirectory = "{home / "sheets"}"\n[command_sheets.dbus]\ntimeout = 0.5\n'
    _ = config.write_text(f'{TRANSPORT}\n{tool}\n[tool_sound.pipewire]\nsink = "call"\n{sheets}', encoding="utf-8")
    return ["--config", str(config)]


async def _launch(arguments: list[str]) -> str:
    async with Client(server_for(arguments)) as client:
        result = await client.call_tool("launch", {"targets": ["https://example.org/radio.ogg"]})
    content = result.content[0]
    return content.text if isinstance(content, types.TextContent) else ""


async def chosen_launch(home: Path, monkeypatch: pytest.MonkeyPatch, bus: str) -> list[str]:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    return await anyio.to_thread.run_sync(chosen, launched(home, monkeypatch), "y\n")


@pytest.mark.anyio
async def test_a_declared_launch_runs_its_program_toward_the_bridge_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bus: str
) -> None:
    arguments = await chosen_launch(tmp_path, monkeypatch, bus)
    heard: list[str] = []
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_launch, arguments)
        heard.append(await anyio.Path(tmp_path / "record").read_text(encoding="utf-8"))
    assert heard[0] == repr([["--control", "dbus", "https://example.org/radio.ogg"], "call"])


@pytest.mark.anyio
async def test_a_declared_launch_of_a_running_tool_starts_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bus: str
) -> None:
    arguments = await chosen_launch(tmp_path, monkeypatch, bus)
    player = await MessageBus(bus_address=bus).connect()
    _ = await player.request_name("org.mpris.MediaPlayer2.vlc")
    try:
        said = await _launch(arguments)
    finally:
        player.disconnect()
    assert said == (
        "VLC already runs under org.mpris.MediaPlayer2.vlc and none of its accepted commands opens "
        "https://example.org/radio.ogg: nothing started"
    )
