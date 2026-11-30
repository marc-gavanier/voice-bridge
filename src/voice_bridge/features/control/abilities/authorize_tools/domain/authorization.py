import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Final, Literal

from voice_bridge.features.control.domain.documents import Unreadable

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from voice_bridge.features.control.domain.tool import Tool

UNSET: Final[tuple[object, ...]] = (None, (), [])

type Decision = Literal["accepted", "refused"]
type Step = Literal["ask", "keep", "recheck", "refused", "unreadable"]
type Fingerprint = str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Signature:
    name: str
    parameters: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    decision: Decision
    declaration: str
    program: str | None
    commands: tuple[Signature, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Question:
    tool: Tool
    commands: tuple[Signature, ...]


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True)


def _set_keys(declaration: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in declaration.items() if value not in UNSET}


def declaration_of(tool: Tool) -> str:
    return canonical(_set_keys(asdict(tool)))


def stored_declaration(declaration: Mapping[str, object]) -> str:
    return canonical(_set_keys(declaration))


def signature(name: str, schema: Mapping[str, object]) -> Signature:
    return Signature(name=name, parameters=canonical(schema))


def acceptance(tool: Tool, program: str | None, commands: tuple[Signature, ...]) -> Choice:
    return Choice(decision="accepted", declaration=declaration_of(tool), program=program, commands=commands)


def refusal(tool: Tool) -> Choice:
    return Choice(decision="refused", declaration=declaration_of(tool), program=None, commands=())


def step_for(tool: Tool, choice: Choice | None, program: Fingerprint | Unreadable) -> Step:
    if choice is None:
        return "ask"
    if choice.decision == "refused":
        return "refused"
    if choice.declaration != declaration_of(tool):
        return "ask"
    if isinstance(program, Unreadable):
        return "unreadable"
    if choice.program != program:
        return "recheck"
    return "keep"


def forgotten(choices: Mapping[str, Choice], tools: Iterable[Tool]) -> tuple[str, ...]:
    declared = {tool.alias for tool in tools}
    return tuple(alias for alias in choices if alias not in declared)


def to_ask(accepted: Iterable[Signature], drawn: Iterable[Signature]) -> tuple[Signature, ...]:
    known = set(accepted)
    return tuple(each for each in drawn if each not in known)


def holds(tool: Tool, choice: Choice | None) -> bool:
    return choice is not None and choice.decision == "accepted" and choice.declaration == declaration_of(tool)


def stands(tool: Tool, choice: Choice | None) -> bool:
    return holds(tool, choice) or (choice is not None and choice.decision == "refused")


def reachable(tools: Iterable[Tool], choices: Mapping[str, Choice]) -> tuple[Tool, ...]:
    return tuple(tool for tool in tools if holds(tool, choices.get(tool.alias)))
