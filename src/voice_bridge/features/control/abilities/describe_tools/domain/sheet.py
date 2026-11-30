import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from voice_bridge.features.control.domain.action import Action

type Json = bool | int | float | str | Sequence[Json] | Mapping[str, Json] | None

MCP_TOOL_NAME: Final = re.compile(r"[A-Za-z0-9_.-]{1,128}")
NO_INPUT: Final[Mapping[str, Json]] = {"type": "object", "properties": {}, "additionalProperties": False}


@dataclass(frozen=True, slots=True, kw_only=True)
class Hints:
    read_only: bool | None
    destructive: bool | None
    idempotent: bool | None
    open_world: bool | None


NO_HINTS: Final = Hints(read_only=None, destructive=None, idempotent=None, open_world=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    action: Action
    description: str
    input_schema: Mapping[str, Json]
    hints: Hints


@dataclass(frozen=True, slots=True, kw_only=True)
class Attempt:
    source: str
    outcome: str
    commands: tuple[Command, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Sheet:
    alias: str
    source: str
    tried: tuple[Attempt, ...]
    commands: tuple[Command, ...]


def _kept(commands: Iterable[Command]) -> tuple[Command, ...]:
    kept: dict[str, Command] = {}
    for command in commands:
        if MCP_TOOL_NAME.fullmatch(command.name):
            _ = kept.setdefault(command.name, command)
    return tuple(kept.values())


def _counted(commands: tuple[Command, ...]) -> str:
    match len(commands):
        case 0:
            return "no command"
        case 1:
            return "1 command"
        case count:
            return f"{count} commands"


def failed(source: str, reason: str) -> Attempt:
    return Attempt(source=source, outcome=reason, commands=())


def listed(source: str, commands: Iterable[Command]) -> Attempt:
    kept = _kept(commands)
    return Attempt(source=source, outcome=_counted(kept), commands=kept)


def sheet_of(alias: str, attempts: Sequence[Attempt]) -> Sheet | None:
    for index, attempt in enumerate(attempts):
        if attempt.commands:
            return Sheet(
                alias=alias, source=attempt.source, tried=tuple(attempts[: index + 1]), commands=attempt.commands
            )
    return None
