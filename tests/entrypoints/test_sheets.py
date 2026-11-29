import sys
from pathlib import Path
from typing import Final

import pytest

from voice_bridge.entrypoints.sheets import main

TRANSPORT: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/voice-bridge/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""
STOPWATCH: Final = """
from mcp.server.mcpserver import MCPServer

server = MCPServer("stopwatch")


@server.tool()
def start() -> str:
    return "started"


server.run()
"""
NOWHERE: Final = "voice-bridge-no-such-program"
NOTHING_FOUND: Final = (
    "no sheet, so no direct orders (mcp: no MCP server declared; dbus: no D-Bus name declared; "
    "cobra: command not found; argcomplete: command not found)"
)


def configured(home: Path, tools: str) -> list[str]:
    config = home / "config.toml"
    sheets = home / "sheets"
    _ = config.write_text(f'{TRANSPORT}\n{tools}\n[command_sheets]\ndirectory = "{sheets}"\n', encoding="utf-8")
    return ["--config", str(config)]


def absent(alias: str) -> str:
    return f'[[tools]]\nalias = "{alias}"\ncommand = "{NOWHERE}"\n'


def stopwatch(home: Path) -> str:
    server = home / "server.py"
    _ = server.write_text(STOPWATCH, encoding="utf-8")
    return f'[[tools]]\nalias = "chrono"\nmcp = {{ command = "{sys.executable}", args = ["{server}"] }}\n'


def test_the_sheet_of_a_declared_tool_is_drawn_up_from_its_mcp_server(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)))
    assert (tmp_path / "sheets" / "chrono.json").is_file()


def test_each_declared_tool_no_source_describes_is_reported_without_a_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(configured(tmp_path, absent("first") + absent("second")))
    assert capsys.readouterr().out == f"first: {NOTHING_FOUND}\nsecond: {NOTHING_FOUND}\n"


def test_only_the_tools_named_have_their_sheet_drawn_up(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main([*configured(tmp_path, absent("first") + absent("second")), "--alias", "second"])
    assert capsys.readouterr().out == f"second: {NOTHING_FOUND}\n"


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"not declared in \[\[tools\]\]: ghost"):
        main([*configured(tmp_path, absent("first")), "--alias", "ghost"])
