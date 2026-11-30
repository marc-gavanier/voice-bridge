from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import (
    LAUNCHING,
    Launching,
    Opening,
    Unopened,
    next_step,
)
from voice_bridge.features.control.domain.action import Action, Argv, DbusMethod

NAME = "org.mpris.MediaPlayer2.vlc"
URIS = st.lists(st.sampled_from(["https://radio.example/fip", "file:///home/me/song.ogg", "a:b"]), max_size=3)
ACTIONS = st.lists(
    st.one_of(
        st.builds(Argv, argv=st.just(("vlc",))),
        st.builds(
            DbusMethod,
            destination=st.sampled_from([NAME, "org.example.other"]),
            path=st.just("/org/mpris/MediaPlayer2"),
            interface=st.sampled_from(["org.mpris.MediaPlayer2.Player", "org.freedesktop.Application"]),
            member=st.sampled_from(["OpenUri", "Open", "Play"]),
            signature=st.sampled_from(["s", "asa{sv}", ""]),
            returns=st.sampled_from(["", "b"]),
        ),
    ),
    max_size=4,
).map(tuple[Action, ...])


@given(ACTIONS, URIS)
def test_a_tool_whose_name_is_free_is_always_launched(actions: tuple[Action, ...], uris: list[str]) -> None:
    assert next_step(NAME, owned=False, actions=actions, uris=tuple(uris)) == LAUNCHING


@given(ACTIONS, URIS)
def test_a_running_tool_is_never_launched_again(actions: tuple[Action, ...], uris: list[str]) -> None:
    assert not isinstance(next_step(NAME, owned=True, actions=actions, uris=tuple(uris)), Launching)


@given(ACTIONS, URIS)
def test_an_opening_calls_an_accepted_method_of_the_tool(actions: tuple[Action, ...], uris: list[str]) -> None:
    step = next_step(NAME, owned=True, actions=actions, uris=tuple(uris))
    assert not isinstance(step, Opening) or (step.call.action in actions and step.call.action.destination == NAME)


@given(ACTIONS, URIS)
def test_unopened_targets_are_the_ones_given(actions: tuple[Action, ...], uris: list[str]) -> None:
    step = next_step(NAME, owned=True, actions=actions, uris=tuple(uris))
    assert not isinstance(step, Unopened) or step.uris == tuple(uris)
