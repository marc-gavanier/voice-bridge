from typing import cast

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.domain.action import (
    Action,
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    McpTool,
    ProgramLaunch,
    action_of,
    document_of,
)

TEXTS = st.text()
ACTIONS = st.one_of(
    st.builds(Argv, argv=st.lists(TEXTS).map(tuple)),
    st.builds(McpTool, name=TEXTS),
    st.builds(
        DbusMethod,
        destination=TEXTS,
        path=TEXTS,
        interface=TEXTS,
        member=TEXTS,
        signature=TEXTS,
        returns=TEXTS,
    ),
    st.builds(
        DbusProperty,
        destination=TEXTS,
        path=TEXTS,
        interface=TEXTS,
        property=TEXTS,
        signature=TEXTS,
        operation=st.sampled_from(["get", "set"]),
    ),
    st.builds(DesktopLaunch, entry=TEXTS, targets=st.sampled_from([None, "file", "files", "uri", "uris"])),
    st.builds(ProgramLaunch, argv=st.lists(TEXTS, min_size=1).map(tuple)),
)


def _json(value: object) -> object:
    return list(cast("tuple[object, ...]", value)) if isinstance(value, tuple) else value


def as_json(action: Action) -> dict[str, object]:
    return {key: _json(value) for key, value in document_of(action).items()}


@given(ACTIONS)
def test_every_action_written_is_read_back_as_it_was(action: Action) -> None:
    assert action_of(document_of(action)) == action


@given(ACTIONS)
def test_every_action_read_back_from_json_is_the_same(action: Action) -> None:
    assert action_of(as_json(action)) == action
