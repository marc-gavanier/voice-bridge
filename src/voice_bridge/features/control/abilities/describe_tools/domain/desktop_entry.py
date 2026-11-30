import re
from dataclasses import dataclass
from functools import reduce
from itertools import takewhile
from typing import TYPE_CHECKING, Final

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_INPUT, Command, Json
from voice_bridge.features.control.domain.action import DesktopLaunch, Targets

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

GROUP: Final = "[Desktop Entry]"
ENTRY: Final = re.compile(r"([A-Za-z0-9-]+) *= *(.*)")
ESCAPES: Final = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
QUOTED_ESCAPES: Final = frozenset('"`$\\')
FIELD_CODES: Final = frozenset("fFuUick")
DEPRECATED_CODES: Final = frozenset("dDnNvm")
ARGUMENT: Final = re.compile(r'(?:"(?:[^"\\]|\\.)*"|[^" ])+', re.DOTALL)
COMMAND_LINE: Final = re.compile(rf" *(?:{ARGUMENT.pattern}(?: +{ARGUMENT.pattern})*)? *", re.DOTALL)
PIECE: Final = re.compile(r'"((?:[^"\\]|\\.)*)"|([^"]+)', re.DOTALL)
STRING_ESCAPE: Final = re.compile(r"\\(.?)", re.DOTALL)
QUOTED_ESCAPE: Final = re.compile(r"\\(.)", re.DOTALL)
PERCENT: Final = re.compile(r"%(.?)", re.DOTALL)
TARGETS: Final[dict[str, Targets]] = {"f": "file", "F": "files", "u": "uri", "U": "uris"}
SINGLE: Final = frozenset({"file", "uri"})
URIS: Final = "Absolute paths, or absolute URIs with their scheme, such as a file, https or rtsp address"
FILES: Final = "Absolute paths of local files, or absolute URIs that GIO can turn into local files"


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldCode:
    code: str


type Part = str | FieldCode
type Argument = tuple[Part, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopEntry:
    name: str
    comment: str
    arguments: tuple[Argument, ...]
    try_exec: str | None


class MalformedExecError(ValueError):
    def __init__(self, value: str) -> None:
        super().__init__(f"not an Exec value of the Desktop Entry specification: {value!r}")


def unescaped(value: str) -> str:
    return STRING_ESCAPE.sub(lambda found: ESCAPES.get(found[1], found[0]), value)


def _group(lines: list[str]) -> Iterable[str]:
    start = lines.index(GROUP) + 1 if GROUP in lines else len(lines)
    return takewhile(lambda line: not line.startswith("["), lines[start:])


def group_entries(text: str) -> dict[str, str]:
    found = [entry for entry in map(ENTRY.fullmatch, _group(text.split("\n"))) if entry is not None]
    return {entry[1]: entry[2] for entry in reversed(found)}


def _quoted(value: str, text: str) -> tuple[Part, ...]:
    def escape(found: re.Match[str]) -> str:
        if found[1] not in QUOTED_ESCAPES:
            raise MalformedExecError(value)
        return found[1]

    def percent(found: re.Match[str]) -> str:
        if found[1] != "%":
            raise MalformedExecError(value)
        return "%"

    return (PERCENT.sub(percent, QUOTED_ESCAPE.sub(escape, text)),)


def _code(value: str, code: str) -> Part:
    if code == "%":
        return "%"
    if code in DEPRECATED_CODES:
        return ""
    if code in FIELD_CODES:
        return FieldCode(code=code)
    raise MalformedExecError(value)


def _unquoted(value: str, text: str) -> tuple[Part, ...]:
    pieces = PERCENT.split(text)
    return tuple(piece if index % 2 == 0 else _code(value, piece) for index, piece in enumerate(pieces))


def _joined(parts: tuple[Part, ...], part: Part) -> tuple[Part, ...]:
    if part == "":
        return parts
    if isinstance(part, str) and parts and isinstance(parts[-1], str):
        return (*parts[:-1], parts[-1] + part)
    return (*parts, part)


def _argument(value: str, text: str) -> Argument | None:
    pieces = (
        _unquoted(value, piece[2]) if piece[1] is None else _quoted(value, piece[1]) for piece in PIECE.finditer(text)
    )
    parts = reduce(_joined, (part for each in pieces for part in each), ())
    return None if not parts and '"' not in text else parts


def exec_arguments(value: str) -> tuple[Argument, ...]:
    if COMMAND_LINE.fullmatch(value) is None:
        raise MalformedExecError(value)
    arguments = (_argument(value, found[0]) for found in ARGUMENT.finditer(value))
    return tuple(argument for argument in arguments if argument is not None)


def desktop_entry(text: str) -> DesktopEntry | None:
    entries = group_entries(text)
    if entries.get("Type") != "Application" or entries.get("Hidden") == "true":
        return None
    if "Name" not in entries or "Exec" not in entries:
        return None
    try:
        arguments = exec_arguments(unescaped(entries["Exec"]))
    except MalformedExecError:
        return None
    try_exec = entries.get("TryExec")
    return DesktopEntry(
        name=unescaped(entries["Name"]),
        comment=unescaped(entries.get("Comment", "")),
        arguments=arguments,
        try_exec=None if try_exec is None else unescaped(try_exec),
    )


def targets_of(arguments: Sequence[Argument]) -> Targets | None:
    codes = (part.code for argument in arguments for part in argument if isinstance(part, FieldCode))
    return next((TARGETS[code] for code in codes if code in TARGETS), None)


def _input(targets: Targets | None) -> Mapping[str, Json]:
    if targets is None:
        return NO_INPUT
    limit: dict[str, Json] = {"maxItems": 1} if targets in SINGLE else {}
    described = FILES if targets.startswith("file") else URIS
    listing: dict[str, Json] = {"type": "array", "items": {"type": "string"}, **limit, "description": described}
    return {"type": "object", "properties": {"targets": listing}, "additionalProperties": False}


def launch_command(entry: DesktopEntry, path: str) -> Command:
    targets = targets_of(entry.arguments)
    return Command(
        name="launch",
        title=f"Launch {entry.name}",
        description=entry.comment,
        input_schema=_input(targets),
        action=DesktopLaunch(entry=path, targets=targets),
    )
