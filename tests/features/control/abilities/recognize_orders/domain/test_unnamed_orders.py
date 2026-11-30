from dataclasses import replace
from typing import Final

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Order,
    ToolCommands,
    Unnamed,
    Unrunnable,
)
from voice_bridge.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Aimed,
    Unaimed,
    aimed,
    remembered,
)
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty
from voice_bridge.features.control.domain.calls import MethodCall, PropertyWrite
from voice_bridge.features.control.domain.running import Running

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
ONE: Final = "org.mpris.MediaPlayer2.one"
TWO: Final = "org.mpris.MediaPlayer2.two"
PATH: Final = "/org/mpris/MediaPlayer2"


def method(destination: str, member: str) -> DbusMethod:
    return DbusMethod(destination=destination, path=PATH, interface=PLAYER, member=member, signature="", returns="")


def volume(destination: str) -> DbusProperty:
    return DbusProperty(
        destination=destination, path=PATH, interface=PLAYER, property="Volume", signature="d", operation="set"
    )


def player(alias: str, destination: str, *members: str) -> ToolCommands:
    commands = tuple(
        Command(name=f"{PLAYER}.{member}", title=member, action=method(destination, member)) for member in members
    )
    level = Command(name=f"{PLAYER}.Volume.Set", title="Volume", action=volume(destination))
    return ToolCommands(alias=alias, commands=(*commands, level))


TOOLS: Final = (player("One", ONE, "Pause", "Play", "Next"), player("Two", TWO, "Pause", "Play"))
PAUSE: Final = Unnamed(intent="HassMediaPause", slots=())
RESUME: Final = Unnamed(intent="HassMediaUnpause", slots=())
NEXT: Final = Unnamed(intent="HassMediaNext", slots=())
LOUDER: Final = Unnamed(intent="HassSetVolume", slots=(("volume_level", 40.0),))
STOP: Final = Unnamed(intent="stop", slots=())
NOTHING: Final = frozenset[str]()


def running(alias: str, name: str, *, active: bool, rank: int | None) -> Running:
    return Running(alias=alias, name=name, active=active, rank=rank)


def order(alias: str, name: str, member: str) -> Order:
    return Order(
        alias=alias,
        command=f"{PLAYER}.{member}",
        call=MethodCall(action=method(name, member), values=()),
        undoable=True,
    )


ONE_PLAYING: Final = running("One", ONE, active=True, rank=None)
TWO_PLAYING: Final = running("Two", TWO, active=True, rank=None)
ONE_PAUSED: Final = running("One", ONE, active=False, rank=None)
TWO_PAUSED: Final = running("Two", TWO, active=False, rank=None)


def test_a_pause_reaches_every_active_tool() -> None:
    assert aimed(PAUSE, (ONE_PLAYING, TWO_PLAYING), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Pause"), order("Two", TWO, "Pause")), refusals=()
    )


def test_a_pause_leaves_a_tool_that_is_not_active() -> None:
    assert aimed(PAUSE, (ONE_PAUSED, TWO_PLAYING), NOTHING, TOOLS) == Aimed(
        orders=(order("Two", TWO, "Pause"),), refusals=()
    )


def test_a_pause_with_nothing_active_reaches_no_tool() -> None:
    assert aimed(PAUSE, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(intent="HassMediaPause", reason="no tool is active")


def test_an_order_reaches_an_instance_under_its_own_name() -> None:
    instance = running("One", f"{ONE}.instance42", active=True, rank=None)
    assert aimed(PAUSE, (instance,), NOTHING, TOOLS) == Aimed(
        orders=(order("One", f"{ONE}.instance42", "Pause"),), refusals=()
    )


def test_an_active_tool_without_the_accepted_command_is_refused() -> None:
    assert aimed(NEXT, (TWO_PLAYING,), NOTHING, TOOLS) == Aimed(
        orders=(),
        refusals=(
            Unrunnable(alias="Two", intent="HassMediaNext", reason=f"Two has no accepted command {PLAYER}.Next"),
        ),
    )


def test_a_resume_reaches_only_the_tools_the_bridge_paused() -> None:
    assert aimed(RESUME, (ONE_PAUSED, TWO_PAUSED), frozenset({TWO}), TOOLS) == Aimed(
        orders=(order("Two", TWO, "Play"),), refusals=()
    )


def test_a_resume_leaves_a_tool_that_plays_again() -> None:
    assert aimed(RESUME, (ONE_PLAYING,), frozenset({ONE}), TOOLS) == Unaimed(
        intent="HassMediaUnpause", reason="the bridge paused no tool that is still paused"
    )


def test_a_resume_after_no_pause_reaches_no_tool() -> None:
    assert aimed(RESUME, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(
        intent="HassMediaUnpause", reason="the bridge paused no tool that is still paused"
    )


def test_next_reaches_the_only_active_tool() -> None:
    assert aimed(NEXT, (ONE_PLAYING, TWO_PAUSED), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Next"),), refusals=()
    )


def test_next_reaches_the_tool_that_became_active_last() -> None:
    first = running("Two", TWO, active=True, rank=1)
    last = running("One", ONE, active=True, rank=2)
    assert aimed(NEXT, (last, first), NOTHING, TOOLS) == Aimed(orders=(order("One", ONE, "Next"),), refusals=())


def test_next_prefers_a_tool_that_became_active_while_watched() -> None:
    watched = running("One", ONE, active=True, rank=3)
    assert aimed(NEXT, (TWO_PLAYING, watched), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Next"),), refusals=()
    )


def test_next_is_ambiguous_between_tools_active_before_the_watch() -> None:
    assert aimed(NEXT, (ONE_PLAYING, TWO_PLAYING), NOTHING, TOOLS) == Unaimed(
        intent="HassMediaNext", reason="several tools are active, none started since the bridge watches: One, Two"
    )


def test_next_with_nothing_active_reaches_no_tool() -> None:
    assert aimed(NEXT, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(intent="HassMediaNext", reason="no tool is active")


def test_the_volume_reaches_the_latest_active_tool_with_its_level() -> None:
    write = PropertyWrite(action=volume(TWO), value=0.4)
    assert aimed(LOUDER, (TWO_PLAYING,), NOTHING, TOOLS) == Aimed(
        orders=(Order(alias="Two", command=f"{PLAYER}.Volume.Set", call=write, undoable=True),), refusals=()
    )


def test_an_order_that_needs_a_name_reaches_no_tool() -> None:
    assert aimed(STOP, (ONE_PLAYING,), NOTHING, TOOLS) == Unaimed(
        intent="stop", reason="this order needs the name of a tool"
    )


def test_an_intent_outside_the_standards_needs_a_name() -> None:
    unknown = replace(PAUSE, intent="HassTurnOff")
    assert aimed(unknown, (ONE_PLAYING,), NOTHING, TOOLS) == Unaimed(
        intent="HassTurnOff", reason="this order needs the name of a tool"
    )


def test_the_bridge_remembers_the_tools_it_paused() -> None:
    assert remembered(PAUSE, frozenset({ONE}), frozenset({TWO})) == {ONE, TWO}


def test_the_bridge_forgets_the_tools_it_resumed() -> None:
    assert remembered(RESUME, frozenset({ONE, TWO}), frozenset({TWO})) == {ONE}


def test_other_orders_change_nothing_the_bridge_remembers() -> None:
    assert remembered(NEXT, frozenset({ONE}), frozenset({TWO})) == {ONE}
