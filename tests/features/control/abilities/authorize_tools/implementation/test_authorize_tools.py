from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    Choice,
    Decision,
    Question,
    Signature,
    acceptance,
    refusal,
    signature,
)
from voice_bridge.features.control.abilities.authorize_tools.domain.ports import Draft
from voice_bridge.features.control.abilities.authorize_tools.implementation.authorize_tools import (
    Authorization,
    recheck,
    reconsider,
    settle,
)
from voice_bridge.features.control.domain.documents import Unreadable
from voice_bridge.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio

CHRONO = Tool(
    alias="chrono", command="chrono", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
)
OTHER_CHRONO = Tool(
    alias="chrono",
    command="stopwatch",
    mcp=None,
    dbus=None,
    dbus_path=None,
    dbus_description=(),
    desktop=None,
    launch=(),
)
START = signature("start", {})
LAP = signature("lap", {})
PROGRAM = "sha256:1"
UNREAD = Unreadable(reason="https://example.org/spec.xml: connection refused")
KEPT_UNREAD = (
    "chrono: its descriptions cannot be read (https://example.org/spec.xml: connection refused), "
    "so its accepted sheet is kept"
)


@dataclass(slots=True)
class Consent:
    answer: Decision | None
    journal: list[str]
    asked: list[Question] = field(default_factory=list[Question])

    def ask(self, question: Question, /) -> Decision | None:
        self.asked.append(question)
        self.journal.append(f"asked {question.tool.alias}")
        return self.answer


@dataclass(slots=True)
class Drawn:
    alias: str
    commands: tuple[Signature, ...]
    shelf: dict[str, tuple[Signature, ...]]
    tried: str = "mcp: 1 command"

    def keep(self) -> str | None:
        if not self.commands:
            _ = self.shelf.pop(self.alias, None)
            return None
        self.shelf[self.alias] = self.commands
        return f"/sheets/{self.alias}.json"


@dataclass(slots=True)
class Sheets:
    commands: tuple[Signature, ...]
    journal: list[str]
    shelf: dict[str, tuple[Signature, ...]] = field(default_factory=dict[str, tuple[Signature, ...]])

    async def draw_up(self, tool: Tool, /) -> Draft:
        self.journal.append(f"probed {tool.alias}")
        return Drawn(alias=tool.alias, commands=self.commands, shelf=self.shelf)

    def remove(self, alias: str, /) -> None:
        _ = self.shelf.pop(alias, None)


@dataclass(slots=True)
class Ledger:
    choices: dict[str, Choice] = field(default_factory=dict[str, Choice])
    saved: int = 0

    def load(self) -> Mapping[str, Choice]:
        return dict(self.choices)

    def save(self, choices: Mapping[str, Choice], /) -> None:
        self.choices = dict(choices)
        self.saved += 1


@dataclass(frozen=True, slots=True)
class Programs:
    program: str | Unreadable | None

    async def fingerprint(self, _tool: Tool, /) -> str | Unreadable | None:
        return self.program


@dataclass(frozen=True, slots=True)
class Bench:
    consent: Consent
    sheets: Sheets
    ledger: Ledger
    journal: list[str]
    program: str | Unreadable | None = PROGRAM

    @property
    def ports(self) -> Authorization:
        return Authorization(
            consent=self.consent, sheets=self.sheets, ledger=self.ledger, programs=Programs(self.program)
        )


def bench(
    answer: Decision | None,
    *,
    commands: tuple[Signature, ...] = (START,),
    choices: Mapping[str, Choice] | None = None,
    shelf: Mapping[str, tuple[Signature, ...]] | None = None,
    program: str | Unreadable | None = PROGRAM,
) -> Bench:
    journal: list[str] = []
    return Bench(
        consent=Consent(answer, journal),
        sheets=Sheets(commands, journal, dict(shelf or {})),
        ledger=Ledger(dict(choices or {})),
        journal=journal,
        program=program,
    )


def accepted(commands: tuple[Signature, ...] = (START,), program: str = PROGRAM) -> dict[str, Choice]:
    return {"chrono": acceptance(CHRONO, program, commands)}


async def test_a_tool_never_chosen_is_probed_only_once_accepted() -> None:
    setup = bench("accepted")
    _ = await settle((CHRONO,), setup.ports)
    assert setup.journal == ["asked chrono", "probed chrono"]


async def test_an_accepted_tool_has_its_sheet_kept_and_its_choice_attested() -> None:
    setup = bench("accepted")
    _ = await settle((CHRONO,), setup.ports)
    assert (setup.sheets.shelf, setup.ledger.choices) == ({"chrono": (START,)}, accepted())


async def test_a_first_question_lists_no_command_since_nothing_was_run() -> None:
    setup = bench("accepted")
    _ = await settle((CHRONO,), setup.ports)
    assert setup.consent.asked == [Question(tool=CHRONO, commands=())]


async def test_an_acceptance_says_where_the_sheet_went() -> None:
    lines = await settle((CHRONO,), bench("accepted").ports)
    assert lines == ("chrono: accepted, its sheet is in /sheets/chrono.json (mcp: 1 command)",)


async def test_an_accepted_tool_no_source_describes_says_it_has_no_direct_orders() -> None:
    lines = await settle((CHRONO,), bench("accepted", commands=()).ports)
    assert lines == ("chrono: accepted, no sheet, so no direct orders (mcp: 1 command)",)


async def test_a_refused_tool_is_never_probed() -> None:
    setup = bench("refused")
    _ = await settle((CHRONO,), setup.ports)
    assert setup.journal == ["asked chrono"]


async def test_a_refusal_is_attested_without_a_sheet() -> None:
    setup = bench("refused", shelf={"chrono": (START,)})
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.sheets.shelf, setup.ledger.choices) == (
        ("chrono: refused, so never run",),
        {},
        {"chrono": refusal(CHRONO)},
    )


async def test_a_tool_left_unanswered_is_neither_probed_nor_attested() -> None:
    setup = bench(None)
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.journal, setup.ledger.choices) == (
        ("chrono: no answer, so out of reach until it is accepted",),
        ["asked chrono"],
        {},
    )


async def test_an_acceptance_that_no_longer_holds_is_withdrawn_when_left_unanswered() -> None:
    setup = bench(None, choices={"chrono": acceptance(OTHER_CHRONO, PROGRAM, (START,))}, shelf={"chrono": (START,)})
    _ = await settle((CHRONO,), setup.ports)
    assert (setup.sheets.shelf, setup.ledger.choices) == ({}, {})


async def test_a_refused_tool_is_not_asked_again_and_keeps_no_sheet() -> None:
    setup = bench("accepted", choices={"chrono": refusal(CHRONO)}, shelf={"chrono": (START,)})
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.journal, setup.sheets.shelf) == ((), [], {})


async def test_an_accepted_tool_whose_program_is_unchanged_is_neither_asked_nor_probed() -> None:
    setup = bench("refused", choices=accepted())
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.journal, setup.ledger.saved) == ((), [], 0)


async def test_a_tool_no_longer_declared_loses_its_sheet_and_its_choice() -> None:
    setup = bench("accepted", choices=accepted(), shelf={"chrono": (START,)})
    lines = await settle((), setup.ports)
    assert (lines, setup.sheets.shelf, setup.ledger.choices) == (
        ("chrono: no longer declared, its sheet and its access are removed",),
        {},
        {},
    )


async def test_a_new_version_with_the_same_commands_keeps_its_acceptance_without_a_question() -> None:
    setup = bench("refused", choices=accepted(program="sha256:0"))
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.journal, setup.ledger.choices) == (
        ("chrono: new version, no new command, still accepted, its sheet is in /sheets/chrono.json (mcp: 1 command)",),
        ["probed chrono"],
        accepted(),
    )


async def test_a_new_version_with_a_new_command_asks_about_that_command() -> None:
    setup = bench("accepted", commands=(START, LAP), choices=accepted(program="sha256:0"))
    _ = await settle((CHRONO,), setup.ports)
    assert setup.consent.asked == [Question(tool=CHRONO, commands=(LAP,))]


async def test_a_new_command_accepted_joins_the_sheet_and_the_acceptance() -> None:
    setup = bench("accepted", commands=(START, LAP), choices=accepted(program="sha256:0"))
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.sheets.shelf, setup.ledger.choices) == (
        ("chrono: accepted with its new commands, its sheet is in /sheets/chrono.json (mcp: 1 command)",),
        {"chrono": (START, LAP)},
        accepted((START, LAP)),
    )


async def test_a_new_command_refused_refuses_the_tool_and_removes_its_sheet() -> None:
    setup = bench("refused", commands=(START, LAP), choices=accepted(program="sha256:0"), shelf={"chrono": (START,)})
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.sheets.shelf, setup.ledger.choices) == (
        ("chrono: refused, its sheet and its access are removed",),
        {},
        {"chrono": refusal(CHRONO)},
    )


async def test_a_new_command_left_unanswered_puts_the_tool_out_of_reach() -> None:
    setup = bench(None, commands=(START, LAP), choices=accepted(program="sha256:0"), shelf={"chrono": (START,)})
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.sheets.shelf, setup.ledger.choices) == (
        ("chrono: no answer, so out of reach until it is accepted",),
        {},
        {},
    )


async def test_a_refused_tool_reconsidered_and_accepted_is_probed() -> None:
    setup = bench("accepted", choices={"chrono": refusal(CHRONO)})
    line = await reconsider(CHRONO, setup.ports)
    assert (line, setup.journal) == (
        "chrono: accepted, its sheet is in /sheets/chrono.json (mcp: 1 command)",
        ["asked chrono", "probed chrono"],
    )


async def test_an_accepted_tool_reconsidered_and_refused_loses_its_sheet() -> None:
    setup = bench("refused", choices=accepted(), shelf={"chrono": (START,)})
    _ = await reconsider(CHRONO, setup.ports)
    assert (setup.sheets.shelf, setup.ledger.choices) == ({}, {"chrono": refusal(CHRONO)})


async def test_a_choice_reconsidered_but_left_unanswered_stays_as_it_was() -> None:
    setup = bench(None, choices={"chrono": refusal(CHRONO)})
    line = await reconsider(CHRONO, setup.ports)
    assert (line, setup.ledger.choices) == (
        "chrono: no answer, so the choice stays as it was",
        {"chrono": refusal(CHRONO)},
    )


async def test_an_accepted_tool_has_its_sheet_drawn_up_again_on_request() -> None:
    setup = bench("refused", choices=accepted())
    line = await recheck(CHRONO, setup.ports)
    assert (line, setup.journal) == (
        "chrono: unchanged, still accepted, its sheet is in /sheets/chrono.json (mcp: 1 command)",
        ["probed chrono"],
    )


async def test_a_tool_not_accepted_never_has_its_sheet_drawn_up_on_request() -> None:
    setup = bench("accepted", choices={"chrono": refusal(CHRONO)})
    line = await recheck(CHRONO, setup.ports)
    assert (line, setup.journal) == ("chrono: not accepted, so never run", [])


async def test_a_tool_accepted_another_way_never_has_its_sheet_drawn_up_on_request() -> None:
    setup = bench("accepted", choices={"chrono": acceptance(OTHER_CHRONO, PROGRAM, ())})
    line = await recheck(CHRONO, setup.ports)
    assert (line, setup.journal) == ("chrono: not accepted, so never run", [])


async def test_an_acceptance_reconsidered_but_left_unanswered_keeps_its_sheet() -> None:
    setup = bench(None, choices=accepted(), shelf={"chrono": (START,)})
    _ = await reconsider(CHRONO, setup.ports)
    assert (setup.sheets.shelf, setup.ledger.choices) == ({"chrono": (START,)}, accepted())


async def test_an_accepted_tool_whose_descriptions_cannot_be_read_keeps_its_sheet_and_its_choice() -> None:
    setup = bench("refused", choices=accepted(), shelf={"chrono": (START,)}, program=UNREAD)
    lines = await settle((CHRONO,), setup.ports)
    assert (lines, setup.journal, setup.sheets.shelf, setup.ledger.choices) == (
        (KEPT_UNREAD,),
        [],
        {"chrono": (START,)},
        accepted(),
    )


async def test_a_sheet_asked_for_while_its_descriptions_cannot_be_read_is_kept() -> None:
    setup = bench("refused", choices=accepted(), shelf={"chrono": (START,)}, program=UNREAD)
    line = await recheck(CHRONO, setup.ports)
    assert (line, setup.journal, setup.sheets.shelf) == (KEPT_UNREAD, [], {"chrono": (START,)})


async def test_a_tool_accepted_while_its_descriptions_cannot_be_read_attests_no_fingerprint() -> None:
    setup = bench("accepted", commands=(), program=UNREAD)
    _ = await settle((CHRONO,), setup.ports)
    assert setup.ledger.choices == {"chrono": acceptance(CHRONO, None, ())}
