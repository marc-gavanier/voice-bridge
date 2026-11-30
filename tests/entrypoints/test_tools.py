from pathlib import Path
from typing import Final

from voice_bridge.entrypoints.tools import tool_servers
from voice_bridge.features.control.domain.tool import McpServer, Tool

PROJECT: Final = Path("/home/me/voice-bridge")
CONFIG: Final = Path("/home/me/.config/voice-bridge/config.toml")


def test_a_tool_with_its_own_mcp_server_is_reached_through_it() -> None:
    chrono = Tool(
        alias="chrono",
        mcp=McpServer(command="stopwatchctl", args=("mcp",)),
        command=None,
        dbus=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert tool_servers((chrono,), project=PROJECT, config=CONFIG) == {"chrono": ("stopwatchctl", ("mcp",))}


def test_an_application_on_d_bus_is_reached_through_the_bridges_service() -> None:
    vlc = Tool(
        alias="VLC",
        dbus="org.mpris.MediaPlayer2.vlc",
        command=None,
        mcp=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert tool_servers((vlc,), project=PROJECT, config=CONFIG) == {
        "VLC": (
            "uv",
            (
                "run",
                "--project",
                str(PROJECT),
                "--frozen",
                "--quiet",
                "voice-bridge-serve-tool",
                "--config",
                str(CONFIG),
                "--alias",
                "VLC",
            ),
        )
    }


def test_a_tool_with_only_a_command_has_no_server() -> None:
    assert (
        tool_servers(
            (
                Tool(
                    alias="gh",
                    command="gh",
                    mcp=None,
                    dbus=None,
                    dbus_path=None,
                    dbus_description=(),
                    desktop=None,
                    launch=(),
                ),
            ),
            project=PROJECT,
            config=CONFIG,
        )
        == {}
    )
