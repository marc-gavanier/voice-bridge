import pytest

from voice_bridge.libraries.claude_code.permissions import (
    allow_rules,
    mcp_servers,
    permission_settings,
    served_by,
    server_names,
)


def test_a_tools_server_is_named_after_its_alias_apart_from_the_bridges_own() -> None:
    assert server_names(["voice", "VLC"]) == {"voice": "tool-voice", "VLC": "tool-vlc"}


def test_a_server_name_keeps_only_letters_and_digits_between_dashes() -> None:
    assert server_names(["Mon chrono_2 "]) == {"Mon chrono_2 ": "tool-mon-chrono-2"}


def test_two_aliases_that_give_the_same_server_name_are_refused() -> None:
    with pytest.raises(ValueError, match="the tools 'my tool' and 'my_tool' would share the MCP server tool-my-tool"):
        _ = server_names(["my tool", "my_tool"])


def test_an_alias_that_gives_no_server_name_is_refused() -> None:
    with pytest.raises(ValueError, match="the tool 'éà' gives no MCP server name: use letters or digits"):
        _ = server_names(["éà"])


def test_an_accepted_server_is_allowed_whole() -> None:
    assert allow_rules(servers=["tool-chrono"], commands=[]) == ["mcp__tool-chrono"]


def test_an_accepted_command_is_allowed_alone_and_with_its_arguments() -> None:
    assert allow_rules(servers=[], commands=["stopwatchctl"]) == ["Bash(stopwatchctl)", "Bash(stopwatchctl *)"]


def test_a_command_a_rule_cannot_name_safely_gets_no_rule() -> None:
    assert allow_rules(servers=[], commands=["stop watch", "a(b)", "x;y"]) == []


def test_the_rules_are_claude_codes_allow_list() -> None:
    assert permission_settings(["mcp__tool-chrono"]) == {"permissions": {"allow": ["mcp__tool-chrono"]}}


def test_each_accepted_server_is_declared_to_claude_code_as_a_stdio_server() -> None:
    assert mcp_servers({"tool-chrono": ("chrono", ("mcp",))}) == {
        "mcpServers": {"tool-chrono": {"type": "stdio", "command": "chrono", "args": ["mcp"]}}
    }


def test_a_tool_of_an_accepted_server_is_served_by_it() -> None:
    assert served_by("mcp__tool-chrono__start", frozenset({"tool-chrono"})) is True


def test_a_tool_of_another_server_is_not_served_by_it() -> None:
    assert served_by("mcp__tool-chrono-2__start", frozenset({"tool-chrono"})) is False


def test_a_server_name_alone_is_not_one_of_its_tools() -> None:
    assert served_by("mcp__tool-chrono", frozenset({"tool-chrono"})) is False
