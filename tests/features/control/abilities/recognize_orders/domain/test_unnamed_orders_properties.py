from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import Command, ToolCommands, Unnamed
from voice_bridge.features.control.abilities.recognize_orders.domain.unnamed_orders import Aimed, aimed, remembered
from voice_bridge.features.control.domain.action import DbusMethod
from voice_bridge.features.control.domain.running import Running

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
NAMES: Final = ("org.mpris.MediaPlayer2.one", "org.mpris.MediaPlayer2.one.instance2", "org.mpris.MediaPlayer2.two")


def commands(destination: str) -> tuple[Command, ...]:
    return tuple(
        Command(
            name=f"{PLAYER}.{member}",
            title=member,
            action=DbusMethod(
                destination=destination, path="/", interface=PLAYER, member=member, signature="", returns=""
            ),
        )
        for member in ("Pause", "Play", "Next", "Previous")
    )


TOOLS: Final = (
    ToolCommands(alias="One", commands=commands(NAMES[0])),
    ToolCommands(alias="Two", commands=commands(NAMES[2])),
)
RUNNING = st.lists(
    st.builds(
        Running,
        alias=st.sampled_from(["One", "Two"]),
        name=st.sampled_from(NAMES),
        active=st.booleans(),
        rank=st.none() | st.integers(min_value=1, max_value=5),
    ),
    unique_by=lambda each: each.name,
).map(tuple)
ORDERS = st.sampled_from(["HassMediaPause", "HassMediaUnpause", "HassMediaNext", "HassMediaPrevious"]).map(
    lambda intent: Unnamed(intent=intent, slots=())
)
PAUSED = st.frozensets(st.sampled_from(NAMES))


def destinations(unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str]) -> set[str]:
    aim = aimed(unnamed, running, paused, TOOLS)
    return {order.call.action.destination for order in aim.orders} if isinstance(aim, Aimed) else set()


@given(ORDERS, RUNNING, PAUSED)
def test_an_unnamed_order_reaches_only_running_names(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str]
) -> None:
    assert destinations(unnamed, running, paused) <= {each.name for each in running}


@given(RUNNING, PAUSED)
def test_a_pause_never_reaches_a_tool_that_is_not_active(running: tuple[Running, ...], paused: frozenset[str]) -> None:
    pause = Unnamed(intent="HassMediaPause", slots=())
    assert destinations(pause, running, paused) <= {each.name for each in running if each.active}


@given(RUNNING, PAUSED)
def test_a_resume_reaches_only_what_the_bridge_paused(running: tuple[Running, ...], paused: frozenset[str]) -> None:
    assert destinations(Unnamed(intent="HassMediaUnpause", slots=()), running, paused) <= paused


@given(PAUSED, PAUSED)
def test_what_was_paused_then_resumed_is_forgotten(paused: frozenset[str], done: frozenset[str]) -> None:
    pause, resume = Unnamed(intent="HassMediaPause", slots=()), Unnamed(intent="HassMediaUnpause", slots=())
    assert not remembered(resume, remembered(pause, paused, done), done) & done
