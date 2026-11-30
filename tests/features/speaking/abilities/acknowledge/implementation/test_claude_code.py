import json
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import anyio
import pytest

from voice_bridge.features.speaking.abilities.acknowledge.implementation.claude_code import (
    SETTINGS,
    ClaudeCode,
    ClaudeCodeSetup,
    claude_code,
    claude_code_argv,
    environment_of,
    warmed_session,
)

pytestmark = pytest.mark.anyio

PATIENCE: Final = 10.0
NO_FLAGS: Final[frozenset[str]] = frozenset()
SETUP: Final = ClaudeCodeSetup(
    executable="claude",
    model="haiku",
    effort="low",
    prompt="Acknowledge.",
    warm_up="Hello.",
    turns=2,
    timeout=5.0,
    retry=0.05,
    grace=5.0,
)
FAKE: Final = """
import json, os, pathlib, sys, time
record = pathlib.Path({record!r})
marker = pathlib.Path({marker!r})
if "fails_once" in {flags!r} and not marker.exists():
    marker.touch()
    sys.exit(1)
pathlib.Path({arguments!r}).write_text(json.dumps({{"cwd": os.getcwd(), "environment": dict(os.environ)}}))
told = "no_init" in {flags!r}
for line in sys.stdin:
    words = json.loads(line)["message"]["content"]
    with record.open("a") as out:
        out.write(f"{{os.getpid()}} {{words}}\\n")
    if not told:
        print(json.dumps({{"type": "system", "subtype": "init", "apiKeySource": {source!r}}}), flush=True)
        told = True
    print(json.dumps({{"type": "assistant", "message": {{"content": []}}}}), flush=True)
    print("[]", flush=True)
    if words == "slow":
        time.sleep(60)
    if words == "die":
        sys.exit(1)
    if words == "garbage":
        print("not json", flush=True)
    failed = words == "error"
    result = {{"type": "result", "subtype": "success", "is_error": failed, "result": "Heard " + words}}
    print(json.dumps(result), flush=True)
    if "leaves" in {flags!r}:
        sys.exit(0)
if "linger" in {flags!r}:
    time.sleep(60)
"""


def fake_claude(directory: Path, *, source: str = "none", flags: frozenset[str] = NO_FLAGS) -> ClaudeCodeSetup:
    path = directory / "claude"
    body = FAKE.format(
        record=str(directory / "record"),
        marker=str(directory / "marker"),
        arguments=str(directory / "arguments"),
        source=source,
        flags=sorted(flags),
    )
    _ = path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o755)
    return replace(SETUP, executable=str(path))


def recorded(directory: Path) -> list[str]:
    return [line.split(" ", 1)[1] for line in (directory / "record").read_text(encoding="utf-8").splitlines()]


def sessions(directory: Path) -> set[str]:
    return {line.split(" ", 1)[0] for line in (directory / "record").read_text(encoding="utf-8").splitlines()}


def started_in(directory: Path) -> tuple[str, dict[str, str]]:
    started = cast("dict[str, str | dict[str, str]]", json.loads((directory / "arguments").read_text(encoding="utf-8")))
    return cast("str", started["cwd"]), cast("dict[str, str]", started["environment"])


async def warm(phrasing: ClaudeCode) -> None:
    with anyio.fail_after(PATIENCE):
        while True:
            if phrasing.current is not None or phrasing.spares.statistics().tasks_waiting_send > 0:
                return
            await anyio.sleep(0.01)


@asynccontextmanager
async def phrasing_by(setup: ClaudeCodeSetup) -> AsyncGenerator[ClaudeCode]:
    async with claude_code(setup, {"PATH": "/usr/bin:/bin"}) as phrasing:
        await warm(phrasing)
        yield phrasing


async def asked(setup: ClaudeCodeSetup, *words: str) -> list[str | None]:
    async with phrasing_by(setup) as phrasing:
        return [await phrasing(each) for each in words]


def test_claude_code_runs_without_tools_hooks_slash_commands_nor_saved_sessions() -> None:
    assert claude_code_argv(SETUP) == [
        "claude",
        "--print",
        "--model",
        "haiku",
        "--effort",
        "low",
        "--system-prompt",
        "Acknowledge.",
        "--tools",
        "",
        "--setting-sources",
        "project",
        "--settings",
        SETTINGS,
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
    ]


def test_the_settings_turn_off_every_hook_and_thinking() -> None:
    assert json.loads(SETTINGS) == {"disableAllHooks": True, "alwaysThinkingEnabled": False}


def test_claude_code_gets_no_key_nor_token_from_the_environment() -> None:
    environ = {"HOME": "/home/me", "PATH": "/bin", "ANTHROPIC_API_KEY": "secret", "ANTHROPIC_AUTH_TOKEN": "secret"}
    assert environment_of(environ) == {"HOME": "/home/me", "PATH": "/bin"}


async def test_a_phrase_is_what_claude_code_answers(tmp_path: Path) -> None:
    assert await asked(fake_claude(tmp_path), "Where are we?") == ["Heard Where are we?"]


async def test_a_session_is_warmed_by_a_first_turn_before_any_words(tmp_path: Path) -> None:
    _ = await asked(fake_claude(tmp_path), "Where are we?")
    assert recorded(tmp_path)[:2] == ["Hello.", "Where are we?"]


async def test_claude_code_runs_in_an_empty_folder_with_the_environment_given(tmp_path: Path) -> None:
    _ = await asked(fake_claude(tmp_path), "Where are we?")
    cwd, environment = started_in(tmp_path)
    assert (cwd.startswith(str(tmp_path)), environment.get("PATH"), "ANTHROPIC_API_KEY" in environment) == (
        False,
        "/usr/bin:/bin",
        False,
    )


async def test_a_session_is_replaced_after_its_turns(tmp_path: Path) -> None:
    _ = await asked(fake_claude(tmp_path), "One.", "Two.", "Three.")
    assert len(sessions(tmp_path)) >= 2


async def test_the_spare_session_is_warm_before_it_is_needed(tmp_path: Path) -> None:
    setup = fake_claude(tmp_path)
    async with phrasing_by(setup) as phrasing:
        _ = await phrasing("One.")
        _ = await phrasing("Two.")
        await warm(phrasing)
        third = await phrasing("Three.")
    assert third == "Heard Three."


async def test_without_a_warm_session_no_phrase_is_written(tmp_path: Path) -> None:
    async with claude_code(fake_claude(tmp_path, source="ANTHROPIC_API_KEY"), {}) as phrasing:
        assert await phrasing("Where are we?") is None


async def test_a_session_paid_by_an_api_key_is_refused(tmp_path: Path) -> None:
    assert await warmed_session(fake_claude(tmp_path, source="ANTHROPIC_API_KEY"), str(tmp_path), {}) is None


async def test_a_session_that_never_tells_how_it_is_paid_is_refused(tmp_path: Path) -> None:
    assert await warmed_session(fake_claude(tmp_path, flags=frozenset({"no_init"})), str(tmp_path), {}) is None


async def test_a_missing_claude_code_gives_no_session(tmp_path: Path) -> None:
    assert await warmed_session(replace(SETUP, executable=str(tmp_path / "absent")), str(tmp_path), {}) is None


async def test_a_session_that_failed_to_start_is_tried_again(tmp_path: Path) -> None:
    assert await asked(fake_claude(tmp_path, flags=frozenset({"fails_once"})), "Where are we?") == [
        "Heard Where are we?"
    ]


async def test_an_error_gives_no_phrase_and_the_next_session_takes_over(tmp_path: Path) -> None:
    setup = replace(fake_claude(tmp_path), turns=10)
    async with phrasing_by(setup) as phrasing:
        failed = await phrasing("error")
        await warm(phrasing)
        after = await phrasing("Where are we?")
    assert (failed, after, len(sessions(tmp_path)) >= 2) == (None, "Heard Where are we?", True)


async def test_a_turn_longer_than_the_timeout_gives_no_phrase(tmp_path: Path) -> None:
    assert await asked(replace(fake_claude(tmp_path), timeout=0.5, grace=0.1), "slow") == [None]


async def test_a_session_that_dies_gives_no_phrase(tmp_path: Path) -> None:
    assert await asked(fake_claude(tmp_path), "die") == [None]


async def test_a_session_that_ended_while_waiting_gives_no_phrase(tmp_path: Path) -> None:
    async with phrasing_by(fake_claude(tmp_path, flags=frozenset({"leaves"}))) as phrasing:
        await anyio.sleep(0.2)
        assert await phrasing("Where are we?") is None


async def test_a_session_that_writes_garbage_gives_no_phrase(tmp_path: Path) -> None:
    assert await asked(fake_claude(tmp_path), "garbage") == [None]


async def test_a_session_that_ignores_the_end_of_its_input_is_killed(tmp_path: Path) -> None:
    setup = replace(fake_claude(tmp_path, flags=frozenset({"linger"})), grace=0.1)
    with anyio.fail_after(PATIENCE):
        assert await asked(setup, "Where are we?") == ["Heard Where are we?"]


async def test_every_session_ends_with_the_phrasing(tmp_path: Path) -> None:
    _ = await asked(fake_claude(tmp_path), "Where are we?")
    assert [await anyio.Path(f"/proc/{pid}").exists() for pid in sessions(tmp_path)] == [False] * len(
        sessions(tmp_path)
    )
