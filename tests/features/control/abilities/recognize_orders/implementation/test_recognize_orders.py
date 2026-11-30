from dataclasses import dataclass, field
from typing import Final

import pytest

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    Unrunnable,
)
from voice_bridge.features.control.abilities.recognize_orders.domain.ports import Grammar
from voice_bridge.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty
from voice_bridge.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
from voice_bridge.features.control.domain.ports import Done, Failed, Outcome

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
TOOLS: Final = (
    ToolCommands(
        alias="Player",
        commands=(
            Command(name=f"{PLAYER}.Pause", title="Pause", action=PAUSE),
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


def orders(intent: Intent | None, bus: Bus | None = None) -> DirectOrders:
    return DirectOrders(grammar=grammar_of(intent), tools=TOOLS, bus=bus or Bus(answer=Done(value=None)))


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
