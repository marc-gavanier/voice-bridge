import io
import json
import sys
from pathlib import Path
from typing import Final, cast

import pytest

from voice_bridge.entrypoints.authorize import main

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


def decisions(home: Path) -> dict[str, str]:
    path = home / "sheets" / "authorizations.state.json"
    state = cast("dict[str, dict[str, dict[str, str]]]", json.loads(path.read_text(encoding="utf-8")))
    return {alias: choice["decision"] for alias, choice in state["tools"].items()}


def answered(text: str) -> io.StringIO:
    return io.StringIO(text)


def test_an_accepted_tool_has_its_sheet_drawn_up(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=answered("y\n"))
    assert ((tmp_path / "sheets" / "chrono.json").is_file(), decisions(tmp_path)) == (True, {"chrono": "accepted"})


def test_a_refused_tool_is_never_run(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=answered("n\n"))
    assert ((tmp_path / "ran").exists(), (tmp_path / "sheets" / "chrono.json").exists(), decisions(tmp_path)) == (
        False,
        False,
        {"chrono": "refused"},
    )


def test_a_tool_left_unanswered_is_never_run(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=answered(""))
    assert (tmp_path / "ran").exists() is False


def test_a_tool_chosen_before_is_not_asked_about_again(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(configured(tmp_path, absent("grep")), answers=answered("n\n"))
    _ = capsys.readouterr()
    main(configured(tmp_path, absent("grep")), answers=answered(""))
    assert capsys.readouterr() == ("", "")


def test_an_accepted_tool_no_source_describes_has_no_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(configured(tmp_path, absent("grep")), answers=answered("y\n"))
    assert capsys.readouterr().out == (
        "grep: accepted, no sheet, so no direct orders (mcp: no MCP server declared; dbus: no D-Bus name declared; "
        "cobra: command not found; argcomplete: command not found)\n"
    )


def test_a_tool_removed_from_the_list_loses_its_sheet(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=answered("y\n"))
    main(configured(tmp_path, absent("grep")), answers=answered("n\n"))
    assert ((tmp_path / "sheets" / "chrono.json").exists(), decisions(tmp_path)) == (False, {"grep": "refused"})


def test_a_refused_tool_named_is_asked_about_again(tmp_path: Path) -> None:
    main(configured(tmp_path, stopwatch(tmp_path)), answers=answered("n\n"))
    main([*configured(tmp_path, stopwatch(tmp_path)), "--alias", "chrono"], answers=answered("y\n"))
    assert decisions(tmp_path) == {"chrono": "accepted"}


def test_a_tool_that_is_not_declared_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"not declared in \[\[tools\]\]: ghost"):
        main([*configured(tmp_path, absent("grep")), "--alias", "ghost"])
