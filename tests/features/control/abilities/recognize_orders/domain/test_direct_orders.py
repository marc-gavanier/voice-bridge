from typing import Final

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    STANDARDS,
    Aim,
    Command,
    Intent,
    Named,
    NotAnOrder,
    Order,
    StandardOrder,
    ToolCommands,
    Unnamed,
    Unrunnable,
    names_of,
    recognized,
    standard_order,
    words_of,
)
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty, DesktopLaunch
from voice_bridge.features.control.domain.calls import MethodCall, PropertyWrite

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
ROOT: Final = "org.mpris.MediaPlayer2"


def dbus(interface: str, member: str, signature: str) -> DbusMethod:
    return DbusMethod(
        destination="org.mpris.MediaPlayer2.player",
        path="/org/mpris/MediaPlayer2",
        interface=interface,
        member=member,
        signature=signature,
        returns="",
    )


def method(action: DbusMethod) -> Command:
    return Command(name=f"{action.interface}.{action.member}", title=action.member, action=action)


VOLUME_SET: Final = DbusProperty(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    property="Volume",
    signature="d",
    operation="set",
)
PAUSE: Final = dbus(PLAYER, "Pause", "")
STOP: Final = dbus(PLAYER, "Stop", "")
PLAY_PAUSE: Final = dbus(PLAYER, "PlayPause", "")
SEEK: Final = dbus(PLAYER, "Seek", "x")
QUIT: Final = dbus(ROOT, "Quit", "")
RESET: Final = dbus("org.example.Timer", "Reset", "")
VOLUME: Final = Command(name=f"{PLAYER}.Volume.Set", title="Volume", action=VOLUME_SET)
LAUNCH: Final = DesktopLaunch(entry="/x.desktop", targets=None)
PLAYER_TOOL: Final = ToolCommands(
    alias="Player",
    commands=(
        *map(method, (PAUSE, STOP, PLAY_PAUSE, SEEK, QUIT)),
        VOLUME,
        Command(name="launch", title="Launch", action=LAUNCH),
        Command(name=f"{PLAYER}.Previous", title="Previous", action=LAUNCH),
    ),
)
TIMER_TOOL: Final = ToolCommands(alias="Timer", commands=(method(RESET),))
TOOLS: Final = (PLAYER_TOOL, TIMER_TOOL)


def intent(name: str, tool: str, *slots: tuple[str, float]) -> Intent:
    return Intent(name=name, tool=tool, slots=slots)


def test_words_are_lower_case_without_punctuation() -> None:
    assert words_of("VLC, Pause!") == "vlc pause"


def test_a_title_in_camel_case_is_said_as_words() -> None:
    assert words_of("PlayPause") == "play pause"


def test_the_alias_and_the_title_of_a_command_without_arguments_is_an_order() -> None:
    assert recognized("Player, play pause.", None, TOOLS) == Order(
        alias="Player",
        command=f"{PLAYER}.PlayPause",
        call=MethodCall(action=PLAY_PAUSE, values=()),
        undoable=True,
    )


def test_a_command_outside_every_standard_cannot_be_undone() -> None:
    assert recognized("Timer reset", None, TOOLS) == Order(
        alias="Timer",
        command="org.example.Timer.Reset",
        call=MethodCall(action=RESET, values=()),
        undoable=False,
    )


def test_stopping_a_player_cannot_be_undone() -> None:
    assert recognized("Player stop", None, TOOLS) == Order(
        alias="Player", command=f"{PLAYER}.Stop", call=MethodCall(action=STOP, values=()), undoable=False
    )


def test_a_command_that_takes_arguments_is_not_an_order_by_its_title() -> None:
    assert recognized("Player seek", None, TOOLS) == NotAnOrder()


def test_a_launch_is_not_an_order_by_its_title() -> None:
    assert recognized("Player launch", None, TOOLS) == NotAnOrder()


def test_a_title_without_the_alias_is_not_an_order() -> None:
    assert recognized("pause", None, TOOLS) == NotAnOrder()


def test_a_sentence_nothing_recognises_is_not_an_order() -> None:
    assert recognized("what time is it", None, TOOLS) == NotAnOrder()


def test_an_intent_of_the_standard_runs_its_command_on_the_named_tool() -> None:
    assert recognized("pause the player", intent("HassMediaPause", "Player"), TOOLS) == Order(
        alias="Player", command=f"{PLAYER}.Pause", call=MethodCall(action=PAUSE, values=()), undoable=True
    )


def test_quitting_closes_the_application_and_cannot_be_undone() -> None:
    assert recognized("quit the player", intent("quit", "Player"), TOOLS) == Order(
        alias="Player", command=f"{ROOT}.Quit", call=MethodCall(action=QUIT, values=()), undoable=False
    )


def test_a_volume_in_percent_is_written_as_a_fraction() -> None:
    assert recognized("set the player to 30 %", intent("HassSetVolume", "Player", ("volume_level", 30.0)), TOOLS) == (
        Order(
            alias="Player",
            command=f"{PLAYER}.Volume.Set",
            call=PropertyWrite(action=VOLUME_SET, value=0.3),
            undoable=True,
        )
    )


def test_a_volume_without_its_level_is_not_runnable() -> None:
    assert recognized("set the player volume", intent("HassSetVolume", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassSetVolume", reason="volume_level was not heard"
    )


def test_an_intent_the_named_tool_has_no_accepted_command_for_is_not_runnable() -> None:
    assert recognized("next on the player", intent("HassMediaNext", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassMediaNext", reason=f"Player has no accepted command {PLAYER}.Next"
    )


def test_an_intent_whose_command_is_not_a_d_bus_call_is_not_runnable() -> None:
    assert recognized("previous on the player", intent("HassMediaPrevious", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassMediaPrevious", reason="Player does not run HassMediaPrevious as the standard says"
    )


def test_an_intent_outside_the_standards_is_not_runnable() -> None:
    assert recognized("turn off the player", intent("HassTurnOff", "Player"), TOOLS) == Unrunnable(
        alias="Player", intent="HassTurnOff", reason="no standard order is HassTurnOff"
    )


def test_an_intent_naming_an_unknown_tool_is_not_runnable() -> None:
    assert recognized("pause the radio", intent("HassMediaPause", "Radio"), TOOLS) == Unrunnable(
        alias="Radio", intent="HassMediaPause", reason="no tool is named Radio"
    )


def test_the_title_of_a_command_wins_over_an_intent() -> None:
    assert recognized("Player stop", intent("HassMediaPause", "Player"), TOOLS) == Order(
        alias="Player", command=f"{PLAYER}.Stop", call=MethodCall(action=STOP, values=()), undoable=False
    )


def test_a_tool_is_named_in_the_domains_of_the_standards_it_follows() -> None:
    assert names_of(TOOLS) == (Named(alias="Player", domains=("media_player",)), Named(alias="Timer", domains=()))


def test_the_standard_intents_are_those_of_the_tables() -> None:
    assert {order.intent for standard in STANDARDS for order in standard.orders} - {None} == {
        "HassMediaPause",
        "HassMediaUnpause",
        "HassMediaNext",
        "HassMediaPrevious",
        "HassSetVolume",
        "stop",
        "quit",
    }


def unnamed(name: str, *slots: tuple[str, float]) -> Intent:
    return Intent(name=name, tool=None, slots=slots)


def test_an_intent_said_without_a_name_is_an_unnamed_order() -> None:
    assert recognized("pause", unnamed("HassMediaPause"), TOOLS) == Unnamed(intent="HassMediaPause", slots=())


def test_an_unnamed_order_keeps_what_was_heard() -> None:
    assert recognized("volume at 30 %", unnamed("HassSetVolume", ("volume_level", 30.0)), TOOLS) == Unnamed(
        intent="HassSetVolume", slots=(("volume_level", 30.0),)
    )


def test_an_order_that_cannot_be_undone_is_never_unnamed() -> None:
    assert recognized("stop", unnamed("stop"), TOOLS) == NotAnOrder()


def test_an_unnamed_intent_outside_the_standards_is_not_an_order() -> None:
    assert recognized("turn off", unnamed("HassTurnOff"), TOOLS) == NotAnOrder()


def test_an_unnamed_intent_of_a_standard_no_tool_follows_is_not_an_order() -> None:
    assert recognized("pause", unnamed("HassMediaPause"), (TIMER_TOOL,)) == NotAnOrder()


def test_a_tool_follows_a_standard_through_the_interface_of_its_actions() -> None:
    root_only = ToolCommands(alias="Player", commands=(method(QUIT),))
    assert recognized("pause", unnamed("HassMediaPause"), (root_only,)) == NotAnOrder()


def test_the_standard_order_of_an_intent_is_found() -> None:
    assert standard_order("HassMediaNext") == StandardOrder(
        intent="HassMediaNext", command="Next", undoable=True, level=None, aim=Aim.LATEST_ACTIVE
    )


def test_an_intent_outside_the_standards_has_no_standard_order() -> None:
    assert standard_order("HassTurnOff") is None
