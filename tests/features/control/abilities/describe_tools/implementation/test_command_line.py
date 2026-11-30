import stat
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.completion import Candidate
from voice_bridge.features.control.abilities.describe_tools.implementation.command_line import (
    Entry,
    executable,
    walk,
)

pytestmark = pytest.mark.anyio

TREE: Mapping[tuple[str, ...], tuple[Candidate, ...]] = {
    (): (Candidate(word="pr", description="Pull requests"), Candidate(word="api", description="")),
    ("pr",): (Candidate(word="create", description="Create one"), Candidate(word="list", description="")),
    ("pr", "create"): (Candidate(word="deeper", description=""),),
}


@dataclass(slots=True)
class Completer:
    tree: Mapping[tuple[str, ...], tuple[Candidate, ...] | None]
    asked: list[tuple[str, ...]] = field(default_factory=list[tuple[str, ...]])

    async def __call__(self, words: tuple[str, ...]) -> tuple[Candidate, ...] | None:
        self.asked.append(words)
        return self.tree.get(words, ())


def entry(*words: str, description: str = "") -> Entry:
    return Entry(words=words, description=description)


def on_path(directory: Path, name: str) -> Path:
    path = directory / name
    _ = path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


async def test_each_command_comes_before_its_subcommands() -> None:
    assert await walk(Completer(TREE), depth=2, largest=100) == (
        entry("pr", description="Pull requests"),
        entry("pr", "create", description="Create one"),
        entry("pr", "list"),
        entry("api"),
    )


async def test_the_walk_does_not_ask_below_its_depth() -> None:
    completer = Completer(TREE)
    _ = await walk(completer, depth=2, largest=100)
    assert completer.asked == [(), ("pr",), ("api",)]


async def test_a_depth_of_one_keeps_the_first_level() -> None:
    assert await walk(Completer(TREE), depth=1, largest=100) == (entry("pr", description="Pull requests"), entry("api"))


async def test_the_walk_stops_at_its_largest_number_of_commands() -> None:
    assert await walk(Completer(TREE), depth=2, largest=2) == (
        entry("pr", description="Pull requests"),
        entry("pr", "create", description="Create one"),
    )


async def test_a_tool_that_does_not_answer_at_the_top_has_no_commands() -> None:
    assert await walk(Completer({(): None}), depth=2, largest=100) is None


async def test_a_command_that_does_not_answer_has_no_subcommands() -> None:
    tree = {(): (Candidate(word="pr", description=""),), ("pr",): None}
    assert await walk(Completer(tree), depth=2, largest=100) == (entry("pr"),)


def test_a_command_is_found_on_the_path_as_its_real_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = on_path(tmp_path, "real-tool")
    (tmp_path / "linked-tool").symlink_to(real)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert executable("linked-tool") == real.resolve()


def test_a_command_missing_from_the_path_is_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert executable("missing-tool") is None
