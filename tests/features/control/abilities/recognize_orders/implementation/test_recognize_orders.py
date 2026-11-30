from dataclasses import dataclass, field, replace
from typing import Final

import pytest

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    Unnamed,
    Unrunnable,
)
from voice_bridge.features.control.abilities.recognize_orders.domain.ports import Grammar
from voice_bridge.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty
from voice_bridge.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
from voice_bridge.features.control.domain.ports import Done, Failed, Outcome
from voice_bridge.features.control.domain.running import Running

pytestmark = pytest.mark.anyio

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
PAUSE: Final = DbusMethod(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    member="Pause",
    signature="",
    returns="",
)
VOLUME: Final = DbusProperty(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    property="Volume",
    signature="d",
    operation="set",
)
PLAY: Final = replace(PAUSE, member="Play")
TOOLS: Final = (
    ToolCommands(
        alias="Player",
        commands=(
            Command(name=f"{PLAYER}.Pause", title="Pause", action=PAUSE),
            Command(name=f"{PLAYER}.Play", title="Play", action=PLAY),
            Command(name=f"{PLAYER}.Volume.Set", title="Volume", action=VOLUME),
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class FixedGrammar:
    intent: Intent | None

    def __call__(self, _text: str, /) -> Intent | None:
        return self.intent


@dataclass(slots=True)
class Bus:
    answer: Outcome
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: MethodCall, /) -> Outcome:
        self.received.append(call)
        return self.answer

    async def read(self, read: PropertyRead, /) -> Outcome:
        self.received.append(read)
        return self.answer

    async def write(self, write: PropertyWrite, /) -> Outcome:
        self.received.append(write)
        return self.answer


def grammar_of(intent: Intent | None) -> Grammar:
    return FixedGrammar(intent)


def nothing_runs() -> tuple[Running, ...]:
    return ()


def orders(intent: Intent | None, bus: Bus | None = None) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(intent), tools=TOOLS, bus=bus or Bus(answer=Done(value=None)), players=nothing_runs
    )


def recognize(text: str, intent: Intent | None) -> Recognition:
    return orders(intent).recognize(text)


PAUSING: Final = Order(
    alias="Player", command=f"{PLAYER}.Pause", call=MethodCall(action=PAUSE, values=()), undoable=True
)
LOUDER: Final = Order(
    alias="Player", command=f"{PLAYER}.Volume.Set", call=PropertyWrite(action=VOLUME, value=0.5), undoable=True
)


def test_an_order_by_its_title_is_recognised() -> None:
    assert recognize("Player pause", None) == PAUSING


def test_an_order_by_the_grammar_is_recognised() -> None:
    assert recognize("pause the player", Intent(name="HassMediaPause", tool="Player", slots=())) == PAUSING


def test_an_intent_that_cannot_run_says_why() -> None:
    assert recognize("next on the player", Intent(name="HassMediaNext", tool="Player", slots=())) == Unrunnable(
        alias="Player", intent="HassMediaNext", reason=f"Player has no accepted command {PLAYER}.Next"
    )


def test_anything_else_is_not_an_order() -> None:
    assert recognize("hello", None) == NotAnOrder()


UNRUNNABLE_LOG: Final = (
    "direct order: 'next on the player' asks HassMediaNext of Player, which cannot run: "
    f"Player has no accepted command {PLAYER}.Next"
)


def test_a_recognised_order_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("Player pause", None)
    assert caplog.messages == [f"direct order: 'Player pause' is {PLAYER}.Pause of Player"]


def test_an_order_that_cannot_run_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("next on the player", Intent(name="HassMediaNext", tool="Player", slots=()))
    assert caplog.messages == [UNRUNNABLE_LOG]


async def test_a_method_order_is_called_on_the_bus() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await orders(None, bus).run(PAUSING)
    assert bus.received == [PAUSING.call]


async def test_a_property_order_is_written_on_the_bus() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await orders(None, bus).run(LOUDER)
    assert bus.received == [LOUDER.call]


async def test_the_outcome_of_the_bus_is_returned() -> None:
    assert await orders(None, Bus(answer=Failed(reason="not running"))).run(PAUSING) == Failed(reason="not running")


PLAYING: Final = (Running(alias="Player", name="org.mpris.MediaPlayer2.player", active=True, rank=None),)
PAUSED: Final = (Running(alias="Player", name="org.mpris.MediaPlayer2.player", active=False, rank=None),)
PAUSE_ALL: Final = Unnamed(intent="HassMediaPause", slots=())
RESUME: Final = Unnamed(intent="HassMediaUnpause", slots=())
NEXT: Final = Unnamed(intent="HassMediaNext", slots=())


@dataclass(slots=True)
class Players:
    running: tuple[Running, ...]

    def __call__(self) -> tuple[Running, ...]:
        return self.running


def unnamed_orders(players: Players, bus: Bus) -> DirectOrders:
    return DirectOrders(grammar=grammar_of(None), tools=TOOLS, bus=bus, players=players)


async def paused_then_resumed(answer: Outcome) -> list[object]:
    players = Players(PLAYING)
    bus = Bus(answer=answer)
    direct = unnamed_orders(players, bus)
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    return bus.received


def test_an_unnamed_order_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("pause", Intent(name="HassMediaPause", tool=None, slots=()))
    assert caplog.messages == ["direct order: 'pause' is HassMediaPause without the name of a tool"]


async def test_an_unnamed_pause_runs_on_the_tool_that_plays() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL)
    assert bus.received == [MethodCall(action=PAUSE, values=())]


async def test_an_unnamed_order_that_runs_has_no_failure() -> None:
    assert await unnamed_orders(Players(PLAYING), Bus(answer=Done(value=None))).run_unnamed(PAUSE_ALL) is None


async def test_a_resume_runs_on_what_the_bridge_paused() -> None:
    assert await paused_then_resumed(Done(value=None)) == [
        MethodCall(action=PAUSE, values=()),
        MethodCall(action=PLAY, values=()),
    ]


async def test_a_pause_that_failed_is_not_resumed() -> None:
    assert await paused_then_resumed(Failed(reason="refused")) == [MethodCall(action=PAUSE, values=())]


async def test_an_unnamed_order_that_reaches_no_tool_says_why() -> None:
    bus = Bus(answer=Done(value=None))
    assert await unnamed_orders(Players(PAUSED), bus).run_unnamed(PAUSE_ALL) == "no tool is active"


async def test_an_unnamed_order_that_fails_says_on_which_tool() -> None:
    bus = Bus(answer=Failed(reason="refused"))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL) == "Player: refused"


async def test_an_unnamed_order_a_tool_cannot_run_says_why() -> None:
    bus = Bus(answer=Done(value=None))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(NEXT) == (
        f"Player: Player has no accepted command {PLAYER}.Next"
    )
