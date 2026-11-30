from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    acceptance,
    declaration_of,
    refusal,
    signature,
    step_for,
    stored_declaration,
)
from voice_bridge.features.control.domain.tool import McpServer, Tool

CHRONO = Tool(
    alias="chrono",
    mcp=McpServer(command="chrono", args=("serve",)),
    command=None,
    dbus=None,
    dbus_path=None,
    dbus_description=(),
    desktop=None,
    launch=(),
)


def test_the_parameters_of_a_command_do_not_depend_on_the_order_of_their_keys() -> None:
    assert signature("start", {"type": "object", "properties": {}}) == signature(
        "start", {"properties": {}, "type": "object"}
    )


def test_the_parameters_of_a_command_are_kept_as_json() -> None:
    assert signature("start", {"type": "object"}).parameters == '{"type": "object"}'


def test_a_declaration_is_kept_as_json_with_the_keys_it_sets() -> None:
    assert declaration_of(CHRONO) == '{"alias": "chrono", "mcp": {"args": ["serve"], "command": "chrono"}}'


def test_a_declaration_keeps_its_descriptions_and_its_desktop_entry() -> None:
    vlc = Tool(
        alias="VLC",
        dbus="org.mpris.vlc",
        dbus_path="/",
        dbus_description=("/spec.xml",),
        desktop="vlc",
        command=None,
        mcp=None,
        launch=(),
    )
    assert declaration_of(vlc) == (
        '{"alias": "VLC", "dbus": "org.mpris.vlc", "dbus_description": ["/spec.xml"], "dbus_path": "/", '
        '"desktop": "vlc"}'
    )


def test_a_declaration_keeps_its_launch_command() -> None:
    vlc = Tool(
        alias="VLC",
        dbus="org.mpris.vlc",
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        command=None,
        mcp=None,
        launch=("cvlc", "--control", "dbus"),
    )
    assert declaration_of(vlc) == '{"alias": "VLC", "dbus": "org.mpris.vlc", "launch": ["cvlc", "--control", "dbus"]}'


def test_a_declaration_kept_without_a_launch_command_is_the_same_declaration() -> None:
    assert stored_declaration({"alias": "chrono", "launch": [], "mcp": {"args": ["serve"], "command": "chrono"}}) == (
        declaration_of(CHRONO)
    )


def test_a_declaration_kept_with_its_unset_keys_is_the_same_declaration() -> None:
    assert stored_declaration(
        {"alias": "chrono", "command": None, "dbus_description": [], "mcp": {"args": ["serve"], "command": "chrono"}}
    ) == declaration_of(CHRONO)


def test_a_refusal_attests_no_program_and_no_command() -> None:
    assert (refusal(CHRONO).program, refusal(CHRONO).commands) == (None, ())


def test_an_acceptance_attests_the_program_and_the_commands_accepted() -> None:
    start = signature("start", {})
    assert (acceptance(CHRONO, "sha256:1", (start,)).program, acceptance(CHRONO, "sha256:1", (start,)).commands) == (
        "sha256:1",
        (start,),
    )


def test_a_refused_tool_declared_another_way_stays_refused() -> None:
    assert (
        step_for(
            Tool(
                alias="chrono",
                command="chrono",
                mcp=None,
                dbus=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            ),
            refusal(CHRONO),
            None,
        )
        == "refused"
    )


def test_an_accepted_tool_whose_program_is_no_longer_found_is_checked_again() -> None:
    assert step_for(CHRONO, acceptance(CHRONO, "sha256:1", ()), None) == "recheck"
