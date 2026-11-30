import stat
import sys
import venv
from pathlib import Path
from typing import Final

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import failed
from voice_bridge.features.control.abilities.describe_tools.implementation.argcomplete import Argcomplete
from voice_bridge.features.control.domain.action import Argv
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

MARK: Final = "# PYTHON_ARGCOMPLETE_OK"
COMPLETER: Final = """
import os
import sys

TREE = {"": ["serve\\tRun the server", "--verbose\\tSay more", "stop"], "serve": ["now"]}


def cli():
    if "_ARGCOMPLETE" in os.environ:
        words = os.environ["COMP_LINE"].split()[1:]
        with open(os.environ["_ARGCOMPLETE_STDOUT_FILENAME"], "w") as answer:
            answer.write("\\n".join(TREE.get(" ".join(words), [])))
        os._exit(0)
    open(WITNESS, "w").close()
    return 0
"""
SOURCE = Argcomplete(timeout=10.0, depth=2, largest=100)
TOOL = Tool(
    alias="fake", command="fake-tool", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
)


def installed(directory: Path, content: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = directory / "bin" / "fake-tool"
    path.parent.mkdir(exist_ok=True)
    _ = path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(path.parent))
    return path


def script(directory: Path, *, mark: str) -> str:
    witness = directory / "witness"
    return f"#!{sys.executable}\n{mark}\nWITNESS = {str(witness)!r}\n{COMPLETER}\nsys.exit(cli())\n"


def console_script(directory: Path, *, mark: str) -> str:
    environment = directory / "venv"
    venv.create(environment, with_pip=False)
    (site,) = (environment / "lib").glob("python3*/site-packages")
    package = site / "faketool"
    package.mkdir()
    _ = (package / "__init__.py").write_text("", encoding="utf-8")
    witness = directory / "witness"
    _ = (package / "main.py").write_text(f"{mark}\nWITNESS = {str(witness)!r}\n{COMPLETER}", encoding="utf-8")
    python = environment / "bin" / "python"
    return f"#!{python}\nimport re\nimport sys\nfrom faketool.main import cli\nif True:\n    sys.exit(cli())\n"


async def test_a_marked_script_lists_its_commands_and_subcommands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = installed(tmp_path, script(tmp_path, mark=MARK), monkeypatch)
    attempt = await SOURCE.commands(TOOL)
    assert tuple((command.name, command.description, command.action) for command in attempt.commands) == (
        ("serve", "Run the server", Argv(argv=(str(path), "serve"))),
        ("serve.now", "", Argv(argv=(str(path), "serve", "now"))),
        ("stop", "", Argv(argv=(str(path), "stop"))),
    )


async def test_a_console_script_whose_module_is_marked_lists_its_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = installed(tmp_path, console_script(tmp_path, mark=MARK), monkeypatch)
    assert (await SOURCE.commands(TOOL)).outcome == "3 commands"


async def test_a_console_script_whose_module_is_not_marked_is_never_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = installed(tmp_path, console_script(tmp_path, mark=""), monkeypatch)
    attempt = await SOURCE.commands(TOOL)
    assert (attempt, (tmp_path / "witness").exists()) == (failed("argcomplete", "not marked for argcomplete"), False)


async def test_a_python_script_without_the_mark_is_never_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = installed(tmp_path, script(tmp_path, mark=""), monkeypatch)
    attempt = await SOURCE.commands(TOOL)
    assert (attempt, (tmp_path / "witness").exists()) == (failed("argcomplete", "not marked for argcomplete"), False)


async def test_a_script_that_is_not_python_is_never_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    witness = tmp_path / "witness"
    _ = installed(tmp_path, f"#!/bin/sh\n{MARK}\ntouch {witness}\n", monkeypatch)
    attempt = await SOURCE.commands(TOOL)
    assert (attempt, witness.exists()) == (failed("argcomplete", "not a python script"), False)


async def test_a_marked_script_that_does_not_answer_has_no_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = installed(tmp_path, f"#!{sys.executable}\n{MARK}\nimport os\nos._exit(0)\n", monkeypatch)
    assert await SOURCE.commands(TOOL) == failed("argcomplete", "no completion answer")


async def test_a_marked_script_that_fails_has_no_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = installed(tmp_path, f"#!{sys.executable}\n{MARK}\nraise SystemExit(2)\n", monkeypatch)
    assert await SOURCE.commands(TOOL) == failed("argcomplete", "no completion answer")


async def test_a_tool_without_a_command_is_not_described_by_argcomplete() -> None:
    assert await SOURCE.commands(
        Tool(
            alias="VLC",
            dbus="org.mpris.MediaPlayer2.vlc",
            command=None,
            mcp=None,
            dbus_path=None,
            dbus_description=(),
            desktop=None,
            launch=(),
        )
    ) == failed("argcomplete", "no command declared")


async def test_a_command_missing_from_the_path_is_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert await SOURCE.commands(TOOL) == failed("argcomplete", "command not found")


async def test_a_command_that_cannot_be_read_is_never_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = installed(tmp_path, script(tmp_path, mark=MARK), monkeypatch)
    path.chmod(stat.S_IXUSR)
    assert await SOURCE.commands(TOOL) == failed("argcomplete", "command unreadable")
