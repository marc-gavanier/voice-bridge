from pathlib import Path

import pytest

from voice_bridge.configuration.settings import (
    DEFAULT_ACTIVITY_SOCKET,
    DEFAULT_LOG_FILE,
    DEFAULT_STOP_FLAG,
    default_config_file,
)
from voice_bridge.entrypoints.arguments import (
    activity_hook_options,
    authorize_options,
    claude_settings_options,
    config_file,
    sheets_options,
    tool_hook_options,
)


def test_the_config_file_is_in_the_user_configuration_directory_by_default() -> None:
    assert config_file("Bridge.", []) == default_config_file()


def test_the_config_file_can_be_given_on_the_command_line() -> None:
    assert config_file("Bridge.", ["--config", "/etc/voice-bridge.toml"]) == Path("/etc/voice-bridge.toml")


def test_the_activity_hook_tells_the_default_socket_and_logs_to_the_default_file() -> None:
    assert vars(activity_hook_options([])) == {"socket": DEFAULT_ACTIVITY_SOCKET, "log_file": DEFAULT_LOG_FILE}


def test_the_activity_hook_takes_its_socket_and_log_file_on_the_command_line() -> None:
    options = activity_hook_options(["--socket", "/run/bridge.sock", "--log-file", "/var/log/bridge.log"])
    assert vars(options) == {"socket": Path("/run/bridge.sock"), "log_file": Path("/var/log/bridge.log")}


def test_the_tool_hook_reads_the_default_stop_flag_in_english_by_default() -> None:
    assert vars(tool_hook_options([])) == {
        "stop_flag": DEFAULT_STOP_FLAG,
        "language": "en",
        "log_file": DEFAULT_LOG_FILE,
        "servers": [],
    }


def test_the_tool_hook_takes_its_stop_flag_language_and_log_file_on_the_command_line() -> None:
    options = tool_hook_options(["--stop-flag", "/run/stop", "--language", "fr", "--log-file", "/var/log/bridge.log"])
    assert vars(options) == {
        "stop_flag": Path("/run/stop"),
        "language": "fr",
        "log_file": Path("/var/log/bridge.log"),
        "servers": [],
    }


def test_the_tool_hook_lets_the_main_agent_use_the_servers_it_is_given() -> None:
    assert tool_hook_options(["--server", "tool-chrono", "--server", "tool-vlc"]).servers == ["tool-chrono", "tool-vlc"]


def test_the_tool_hook_refuses_an_unknown_language() -> None:
    with pytest.raises(SystemExit):
        _ = tool_hook_options(["--language", "xx"])


def test_the_claude_settings_name_the_project_they_run_from() -> None:
    assert claude_settings_options(["--project", "/src/voice-bridge"]).project == Path("/src/voice-bridge")


def test_the_claude_settings_are_printed_by_default() -> None:
    assert claude_settings_options(["--project", "/src/voice-bridge"]).mcp_servers is False


def test_the_claude_settings_may_print_the_mcp_servers_of_the_accepted_tools_instead() -> None:
    assert claude_settings_options(["--project", "/src/voice-bridge", "--mcp-servers"]).mcp_servers is True


def test_every_declared_tool_is_settled_by_default() -> None:
    assert vars(authorize_options([])) == {"config": default_config_file(), "aliases": []}


def test_some_tools_may_be_asked_about_again() -> None:
    options = authorize_options(["--config", "/etc/vb.toml", "--alias", "VLC", "--alias", "chrono"])
    assert vars(options) == {"config": Path("/etc/vb.toml"), "aliases": ["VLC", "chrono"]}


def test_the_sheets_of_every_declared_tool_are_drawn_up_by_default() -> None:
    assert vars(sheets_options([])) == {"config": default_config_file(), "aliases": []}


def test_the_sheets_may_be_drawn_up_for_some_tools_only() -> None:
    options = sheets_options(["--config", "/etc/vb.toml", "--alias", "VLC", "--alias", "chrono"])
    assert vars(options) == {"config": Path("/etc/vb.toml"), "aliases": ["VLC", "chrono"]}
