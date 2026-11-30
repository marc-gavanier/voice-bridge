import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import anyio
import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import failed
from voice_bridge.features.control.abilities.describe_tools.implementation.cobra import Cobra
from voice_bridge.features.control.domain.action import Argv
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

COBRA_BINARY = b"\x7fELF\x02\x01\x01 github.com/spf13/cobra.(*Command).__complete"
ROOT = "pr\tManage pull requests\ncompletion\tGenerate completions\n:4\n"
PR = "create\tCreate a pull request\n:4\n"


@dataclass(slots=True)
class Recorded:
    answers: Mapping[tuple[str, ...], str | None]
    asked: list[tuple[tuple[str, ...], Mapping[str, str]]] = field(
        default_factory=list[tuple[tuple[str, ...], Mapping[str, str]]]
    )

    async def __call__(self, argv: Sequence[str], /, *, environment: Mapping[str, str]) -> str | None:
        self.asked.append((tuple(argv), environment))
        return self.answers.get(tuple(argv[2:]), ":4\n")


async def endless(_argv: Sequence[str], /, *, environment: Mapping[str, str]) -> str | None:
    await anyio.sleep(30)
    return str(environment)


def installed(directory: Path, content: bytes, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = directory / "gh"
    _ = path.write_bytes(content)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(directory))
    return path


def cobra(answers: Mapping[tuple[str, ...], str | None]) -> tuple[Cobra, Recorded]:
    recorded = Recorded(answers)
    return Cobra(timeout=3.0, depth=2, largest=100, run=recorded), recorded


GH = Tool(alias="gh", command="gh", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=())


async def test_a_cobra_tool_lists_its_commands_and_subcommands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = installed(tmp_path, COBRA_BINARY, monkeypatch)
    source, _ = cobra({("",): ROOT, ("pr", ""): PR})
    attempt = await source.commands(GH)
    assert tuple((command.name, command.description, command.action) for command in attempt.commands) == (
        ("pr", "Manage pull requests", Argv(argv=(str(path), "pr"))),
        ("pr.create", "Create a pull request", Argv(argv=(str(path), "pr", "create"))),
    )


async def test_a_cobra_tool_is_asked_with_its_real_path_and_nothing_more_in_its_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = installed(tmp_path, COBRA_BINARY, monkeypatch)
    source, recorded = cobra({("",): ":4\n"})
    _ = await source.commands(GH)
    assert recorded.asked == [((str(path), "__complete", ""), {})]


async def test_a_cobra_tool_that_outlasts_its_time_has_no_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = installed(tmp_path, COBRA_BINARY, monkeypatch)
    source = Cobra(timeout=0.05, depth=2, largest=100, run=endless)
    with anyio.fail_after(10):
        assert await source.commands(GH) == failed("cobra", "no completion answer")


async def test_a_cobra_tool_that_lists_nothing_has_no_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = installed(tmp_path, COBRA_BINARY, monkeypatch)
    source, _ = cobra({("",): ":4\n"})
    assert await source.commands(GH) == failed("cobra", "no command")


async def test_a_cobra_tool_that_does_not_answer_has_no_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = installed(tmp_path, COBRA_BINARY, monkeypatch)
    source, _ = cobra({("",): None})
    assert await source.commands(GH) == failed("cobra", "no completion answer")


async def test_a_tool_not_built_with_cobra_is_never_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = installed(tmp_path, b"#!/bin/sh\necho github.com/spf13/cobra __complete\n", monkeypatch)
    source, recorded = cobra({})
    assert (await source.commands(GH), recorded.asked) == (failed("cobra", "not built with cobra"), [])


async def test_a_tool_without_a_command_is_not_described_by_cobra() -> None:
    source, _ = cobra({})
    assert await source.commands(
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
    ) == failed("cobra", "no command declared")


async def test_a_command_missing_from_the_path_is_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    source, _ = cobra({})
    assert await source.commands(GH) == failed("cobra", "command not found")


async def test_a_command_that_cannot_be_read_is_never_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = installed(tmp_path, COBRA_BINARY, monkeypatch)
    path.chmod(stat.S_IXUSR)
    source, recorded = cobra({})
    assert (await source.commands(GH), recorded.asked) == (failed("cobra", "command unreadable"), [])
