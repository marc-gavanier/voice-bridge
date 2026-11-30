from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never, cast

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    Choice,
    Question,
    acceptance,
    forgotten,
    holds,
    refusal,
    stands,
    step_for,
    to_ask,
)
from voice_bridge.features.control.domain.documents import Unreadable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from voice_bridge.features.control.abilities.authorize_tools.domain.ports import (
        Consent,
        Draft,
        Ledger,
        Programs,
        Sheets,
    )
    from voice_bridge.features.control.domain.tool import Tool

OUT_OF_REACH = "no answer, so out of reach until it is accepted"


@dataclass(frozen=True, slots=True, kw_only=True)
class Authorization:
    consent: Consent
    sheets: Sheets
    ledger: Ledger
    programs: Programs


@dataclass(slots=True)
class _Session:
    ports: Authorization
    choices: dict[str, Choice]

    def record(self, alias: str, choice: Choice | None) -> None:
        if choice is None:
            _ = self.choices.pop(alias, None)
        else:
            self.choices[alias] = choice
        self.ports.ledger.save(self.choices)

    def withdraw(self, alias: str, choice: Choice | None) -> None:
        self.ports.sheets.remove(alias)
        self.record(alias, choice)


def _session(ports: Authorization) -> _Session:
    return _Session(ports=ports, choices=dict(ports.ledger.load()))


def _sheet(draft: Draft) -> str:
    location = draft.keep()
    if location is None:
        return f"no sheet, so no direct orders ({draft.tried})"
    return f"its sheet is in {location} ({draft.tried})"


def _kept_unread(tool: Tool, unread: Unreadable) -> str:
    return f"{tool.alias}: its descriptions cannot be read ({unread.reason}), so its accepted sheet is kept"


async def _first(tool: Tool, session: _Session, *, unanswered: str) -> str:
    fingerprint = await session.ports.programs.fingerprint(tool)
    program = None if isinstance(fingerprint, Unreadable) else fingerprint
    answer = session.ports.consent.ask(Question(tool=tool, commands=()))
    match answer:
        case "accepted":
            draft = await session.ports.sheets.draw_up(tool)
            where = _sheet(draft)
            session.record(tool.alias, acceptance(tool, program, draft.commands))
            return f"{tool.alias}: accepted, {where}"
        case "refused":
            session.withdraw(tool.alias, refusal(tool))
            return f"{tool.alias}: refused, so never run"
        case None:
            if not stands(tool, session.choices.get(tool.alias)):
                session.withdraw(tool.alias, None)
            return f"{tool.alias}: {unanswered}"
        case _:
            assert_never(answer)


async def _again(tool: Tool, accepted: Choice, session: _Session) -> str:
    program = await session.ports.programs.fingerprint(tool)
    if isinstance(program, Unreadable):
        return _kept_unread(tool, program)
    draft = await session.ports.sheets.draw_up(tool)
    added = to_ask(accepted.commands, draft.commands)
    if not added:
        where = _sheet(draft)
        session.record(tool.alias, acceptance(tool, program, draft.commands))
        change = "unchanged" if program == accepted.program else "new version, no new command"
        return f"{tool.alias}: {change}, still accepted, {where}"
    answer = session.ports.consent.ask(Question(tool=tool, commands=added))
    match answer:
        case "accepted":
            where = _sheet(draft)
            session.record(tool.alias, acceptance(tool, program, draft.commands))
            return f"{tool.alias}: accepted with its new commands, {where}"
        case "refused":
            session.withdraw(tool.alias, refusal(tool))
            return f"{tool.alias}: refused, its sheet and its access are removed"
        case None:
            session.withdraw(tool.alias, None)
            return f"{tool.alias}: {OUT_OF_REACH}"
        case _:
            assert_never(answer)


async def _settled(tool: Tool, session: _Session) -> str | None:
    choice = session.choices.get(tool.alias)
    if choice is None:
        return await _first(tool, session, unanswered=OUT_OF_REACH)
    program = await session.ports.programs.fingerprint(tool)
    step = step_for(tool, choice, program)
    match step:
        case "ask":
            return await _first(tool, session, unanswered=OUT_OF_REACH)
        case "recheck":
            return await _again(tool, choice, session)
        case "refused":
            session.ports.sheets.remove(tool.alias)
            return None
        case "unreadable":
            return _kept_unread(tool, cast("Unreadable", program))
        case "keep":
            return None
        case _:
            assert_never(step)


async def settle(tools: Sequence[Tool], ports: Authorization) -> tuple[str, ...]:
    session = _session(ports)
    lines: list[str] = []
    for alias in forgotten(session.choices, tools):
        session.withdraw(alias, None)
        lines.append(f"{alias}: no longer declared, its sheet and its access are removed")
    for tool in tools:
        line = await _settled(tool, session)
        if line is not None:
            lines.append(line)
    return tuple(lines)


async def reconsider(tool: Tool, ports: Authorization) -> str:
    return await _first(tool, _session(ports), unanswered="no answer, so the choice stays as it was")


async def recheck(tool: Tool, ports: Authorization) -> str:
    session = _session(ports)
    choice = session.choices.get(tool.alias)
    if choice is None or not holds(tool, choice):
        return f"{tool.alias}: not accepted, so never run"
    return await _again(tool, choice, session)
