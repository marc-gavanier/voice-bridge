from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    acceptance,
    declaration_of,
    refusal,
    signature,
    step_for,
)
from voice_bridge.features.control.domain.tool import McpServer, Tool

CHRONO = Tool(alias="chrono", mcp=McpServer(command="chrono", args=("serve",)))


def test_the_parameters_of_a_command_do_not_depend_on_the_order_of_their_keys() -> None:
    assert signature("start", {"type": "object", "properties": {}}) == signature(
        "start", {"properties": {}, "type": "object"}
    )


def test_the_parameters_of_a_command_are_kept_as_json() -> None:
    assert signature("start", {"type": "object"}).parameters == '{"type": "object"}'


def test_a_declaration_is_kept_as_json() -> None:
    assert declaration_of(CHRONO) == (
        '{"alias": "chrono", "command": null, "dbus": null, "mcp": {"args": ["serve"], "command": "chrono"}}'
    )


def test_a_refusal_attests_no_program_and_no_command() -> None:
    assert (refusal(CHRONO).program, refusal(CHRONO).commands) == (None, ())


def test_an_acceptance_attests_the_program_and_the_commands_accepted() -> None:
    start = signature("start", {})
    assert (acceptance(CHRONO, "sha256:1", (start,)).program, acceptance(CHRONO, "sha256:1", (start,)).commands) == (
        "sha256:1",
        (start,),
    )


def test_a_refused_tool_declared_another_way_stays_refused() -> None:
    assert step_for(Tool(alias="chrono", command="chrono"), refusal(CHRONO), None) == "refused"


def test_an_accepted_tool_whose_program_is_no_longer_found_is_checked_again() -> None:
    assert step_for(CHRONO, acceptance(CHRONO, "sha256:1", ()), None) == "recheck"
