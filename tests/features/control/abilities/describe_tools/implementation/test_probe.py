import stat
from pathlib import Path

import anyio
import pytest

from voice_bridge.features.control.abilities.describe_tools.implementation.probe import (
    LARGEST_ANSWER,
    neutral_environment,
    probe,
)

pytestmark = pytest.mark.anyio

PATIENCE = 10.0


def program(directory: Path, body: str) -> str:
    path = directory / "fake-tool"
    _ = path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


async def test_the_answer_of_a_program_that_succeeds_is_its_output(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, 'echo "$1"'), "start"], environment={}) == "start\n"


async def test_a_program_that_fails_gives_no_answer(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, "echo start; exit 1")], environment={}) is None


async def test_a_missing_program_gives_no_answer(tmp_path: Path) -> None:
    assert await probe([str(tmp_path / "missing")], environment={}) is None


async def test_a_cancelled_program_is_killed_with_its_children(tmp_path: Path) -> None:
    witness = tmp_path / "witness"
    tool = program(tmp_path, f"(sleep 0.3; touch {witness}) & sleep 30")
    with anyio.move_on_after(0.1):
        _ = await probe([tool], environment={})
    await anyio.sleep(0.5)
    assert not witness.exists()


async def test_an_answer_larger_than_a_mebibyte_is_refused(tmp_path: Path) -> None:
    tool = program(tmp_path, f"head -c {LARGEST_ANSWER + 1} /dev/zero; sleep 30")
    with anyio.fail_after(PATIENCE):
        assert await probe([tool], environment={}) is None


async def test_an_answer_of_a_mebibyte_is_kept(tmp_path: Path) -> None:
    answer = await probe([program(tmp_path, f"head -c {LARGEST_ANSWER} /dev/zero")], environment={})
    assert answer == "\0" * LARGEST_ANSWER


async def test_a_program_reads_nothing_from_its_input(tmp_path: Path) -> None:
    with anyio.fail_after(PATIENCE):
        assert await probe([program(tmp_path, "cat")], environment={}) == ""


async def test_a_program_runs_in_an_empty_directory(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, "ls -A")], environment={}) == ""


async def test_a_program_sees_only_the_neutral_environment_and_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SECRET_TOKEN", "hidden")
    tool = program(tmp_path, 'printf \'%s|%s|%s\' "${SECRET_TOKEN-unset}" "$ASKED" "$NO_COLOR"')
    assert await probe([tool], environment={"ASKED": "yes"}) == "unset|yes|1"


def test_the_neutral_environment_keeps_the_path_and_the_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("HOME", "/home/someone")
    monkeypatch.setenv("DISPLAY", ":0")
    assert neutral_environment() == {
        "PATH": "/usr/bin",
        "HOME": "/home/someone",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }


def test_the_neutral_environment_leaves_out_what_is_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HOME")
    assert "HOME" not in neutral_environment()
