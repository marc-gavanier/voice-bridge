import io
import sys
from pathlib import Path
from typing import Final

import pytest

from voice_bridge.entrypoints.authorize import main as authorize
from voice_bridge.entrypoints.sheets import main

TRANSPORT: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/voice-bridge/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""
STOPWATCH: Final = """
import pathlib
import sys

from mcp.server.mcpserver import MCPServer

pathlib.Path(sys.argv[1]).touch()
server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    return "started"


server.run()
"""
NOWHERE: Final = "voice-bridge-no-such-program"


def configured(home: Path, tools: str) -> list[str]:
    config = home / "config.toml"
    _ = config.write_text(
        f'{TRANSPORT}\n{tools}\n[command_sheets]\ndirectory = "{home / "sheets"}"\n', encoding="utf-8"
    )
    return ["--config", str(config)]


def stopwatch(home: Path) -> str:
    server = home / "server.py"
    ran = home / "ran"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    return f'[[tools]]\nalias = "chrono"\nmcp = {{ command = "{sys.executable}", args = ["{server}", "{ran}"] }}\n'


def absent(alias: str) -> str:
    return f'[[tools]]\nalias = "{alias}"\ncommand = "{NOWHERE}"\n'


def accepted(arguments: list[str]) -> list[str]:
    authorize(arguments, answers=io.StringIO("y\n"))
    return arguments


def test_the_sheet_of_an_accepted_tool_is_drawn_up_again(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    arguments = accepted(configured(tmp_path, stopwatch(tmp_path)))
    _ = capfd.readouterr()
    main(arguments, answers=io.StringIO(""))
    assert capfd.readouterr().out == (
        f"chrono: new version, no new command, still accepted, its sheet is in {tmp_path / 'sheets' / 'chrono.json'} "
        "(mcp: 1 command)\n"
    )


def test_a_tool_not_accepted_is_never_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=io.StringIO("y\n"))
    assert (capsys.readouterr().out, (tmp_path / "ran").exists()) == ("chrono: not accepted, so never run\n", False)


def test_only_the_tools_named_have_their_sheet_drawn_up(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main([*configured(tmp_path, absent("first") + absent("second")), "--alias", "second"])
    assert capsys.readouterr().out == "second: not accepted, so never run\n"


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"not declared in \[\[tools\]\]: ghost"):
        main([*configured(tmp_path, absent("first")), "--alias", "ghost"])
