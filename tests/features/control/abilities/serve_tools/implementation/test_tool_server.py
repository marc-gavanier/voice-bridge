import io
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Final, cast

import anyio
import pytest
from mcp import Client, types

from voice_bridge.features.control.abilities.serve_tools.domain.ports import Launcher, Starter
from voice_bridge.features.control.abilities.serve_tools.implementation.tool_server import (
    Runners,
    serve_over_stdio,
    tool_server,
)
from voice_bridge.features.control.domain.action import (
    Action,
    Argv,
    DbusMethod,
    DbusProperty,
    DesktopLaunch,
    ProgramLaunch,
    document_of,
)
from voice_bridge.features.control.domain.calls import (
    Launch,
    MethodCall,
    PropertyRead,
    PropertyWrite,
    Start,
)
from voice_bridge.features.control.domain.ports import Done, Failed, Outcome
from voice_bridge.features.control.implementation.served_commands import Accepts, served_commands

pytestmark = pytest.mark.anyio

PLAYER: Final = {
    "destination": "org.mpris.MediaPlayer2.vlc",
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
}
SEEK: Final = DbusMethod(**PLAYER, member="Seek", signature="x", returns="")
VOLUME: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="get")
SET_VOLUME: Final = DbusProperty(**PLAYER, property="Volume", signature="d", operation="set")
LAUNCH: Final = DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")
SEEK_SCHEMA: Final = {
    "type": "object",
    "properties": {"Offset": {"type": "integer"}},
    "required": ["Offset"],
    "additionalProperties": False,
}


def tool(name: str, action: Action | None, schema: Mapping[str, object] | None = None) -> types.Tool:
    meta = {} if action is None else {"voice-bridge/action": document_of(action)}
    return types.Tool.model_validate(
        {"name": name, "inputSchema": schema or {"type": "object", "properties": {}}, "_meta": meta}
    )


def sheet(*tools: types.Tool) -> str:
    return types.ListToolsResult(tools=list(tools)).model_dump_json(by_alias=True, exclude_none=True)


SHEET: Final = sheet(
    tool("org.mpris.MediaPlayer2.Player.Seek", SEEK, SEEK_SCHEMA),
    tool("org.mpris.MediaPlayer2.Player.Volume.Get", VOLUME),
    tool("org.mpris.MediaPlayer2.Player.Volume.Set", SET_VOLUME),
    tool("launch", LAUNCH),
    tool("pr.create", Argv(argv=("gh", "pr", "create"))),
    tool("unknown", None),
)


def everything(_name: str, _schema: Mapping[str, object]) -> bool:
    return True


def nothing_but_seek(name: str, _schema: Mapping[str, object]) -> bool:
    return name.endswith(".Seek")


@dataclass(slots=True)
class Bus:
    answer: Outcome = field(default_factory=lambda: Done(value=None))
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: MethodCall, /) -> Outcome:
        self.received.append(call)
        return self.answer

    async def read(self, read: PropertyRead, /) -> Outcome:
        self.received.append(read)
        return self.answer

    async def write(self, write: PropertyWrite, /) -> Outcome:
        self.received.append(write)
        return self.answer

    async def launch(self, launch: Launch, /) -> Outcome:
        self.received.append(launch)
        return self.answer

    async def start(self, start: Start, /) -> Outcome:
        self.received.append(start)
        return self.answer


@dataclass(slots=True)
class Instance:
    checked: list[tuple[str, ...]] = field(default_factory=list[tuple[str, ...]])

    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome:
        self.checked.append(targets)
        return await start()


def runners_of(bus: Bus, launcher: Launcher, starter: Starter, instance: Instance | None = None) -> Runners:
    return Runners(bus=bus, launcher=launcher, starter=starter, instance=instance or Instance())


def server(bus: Bus, accepts: Accepts = everything) -> Client:
    commands = served_commands(SHEET, accepts)
    return Client(tool_server(name="tool-vlc", alias="VLC", commands=commands, runners=runners_of(bus, bus, bus)))


async def listed(client: Client) -> list[str]:
    async with client:
        return [each.name for each in (await client.list_tools()).tools]


async def called(client: Client, name: str, arguments: dict[str, object]) -> types.CallToolResult:
    async with client:
        return await client.call_tool(name, arguments)


def text_of(result: types.CallToolResult) -> tuple[str, bool]:
    content = result.content[0]
    return (content.text if isinstance(content, types.TextContent) else ""), result.is_error


async def test_the_tools_listed_are_the_commands_served() -> None:
    assert await listed(server(Bus(), nothing_but_seek)) == ["org.mpris.MediaPlayer2.Player.Seek"]


async def test_a_method_is_called_on_the_bus_with_its_arguments() -> None:
    bus = Bus()
    _ = await called(server(bus), "org.mpris.MediaPlayer2.Player.Seek", {"Offset": 5})
    assert bus.received == [MethodCall(action=SEEK, values=(5,))]


async def test_a_call_with_nothing_returned_is_done() -> None:
    assert text_of(await called(server(Bus()), "org.mpris.MediaPlayer2.Player.Seek", {"Offset": 5})) == (
        "done",
        False,
    )


async def test_a_value_returned_comes_back_as_json() -> None:
    result = await called(server(Bus(Done(value={"volume": 0.5}))), "org.mpris.MediaPlayer2.Player.Volume.Get", {})
    assert text_of(result) == (json.dumps({"volume": 0.5}), False)


async def test_a_property_is_read_from_the_bus() -> None:
    bus = Bus()
    _ = await called(server(bus), "org.mpris.MediaPlayer2.Player.Volume.Get", {})
    assert bus.received == [PropertyRead(action=VOLUME)]


async def test_a_property_is_written_to_the_bus() -> None:
    bus = Bus()
    _ = await called(server(bus), "org.mpris.MediaPlayer2.Player.Volume.Set", {"value": 0.5})
    assert bus.received == [PropertyWrite(action=SET_VOLUME, value=0.5)]


async def test_an_application_is_launched_with_its_targets() -> None:
    bus = Bus()
    _ = await called(server(bus), "launch", {"targets": ["/home/me/song.ogg"]})
    assert bus.received == [Launch(action=LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Instance()
    commands = served_commands(SHEET, everything)
    client = Client(
        tool_server(name="tool-vlc", alias="VLC", commands=commands, runners=runners_of(Bus(), Bus(), Bus(), instance))
    )
    _ = await called(client, "launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


PLAYER_LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


async def test_a_declared_launch_looks_at_the_running_instance_with_its_targets_first() -> None:
    instance = Instance()
    commands = served_commands(sheet(tool("launch", PLAYER_LAUNCH)), everything)
    client = Client(
        tool_server(name="tool-vlc", alias="VLC", commands=commands, runners=runners_of(Bus(), Bus(), Bus(), instance))
    )
    _ = await called(client, "launch", {"targets": ["/home/me/song.ogg"]})
    assert instance.checked == [("/home/me/song.ogg",)]


async def test_a_declared_launch_starts_its_program_with_its_targets() -> None:
    bus = Bus()
    commands = served_commands(sheet(tool("launch", PLAYER_LAUNCH)), everything)
    client = Client(tool_server(name="tool-vlc", alias="VLC", commands=commands, runners=runners_of(bus, bus, bus)))
    _ = await called(client, "launch", {"targets": ["/home/me/song.ogg"]})
    assert bus.received == [Start(action=PLAYER_LAUNCH, targets=("/home/me/song.ogg",))]


async def test_a_failure_is_an_error_that_says_why() -> None:
    result = await called(server(Bus(Failed(reason="not running"))), "launch", {})
    assert text_of(result) == ("not running", True)


async def test_a_refused_call_runs_nothing() -> None:
    bus = Bus()
    result = await called(server(bus), "launch", {"targets": ["--sout=file"]})
    assert (text_of(result), bus.received) == (
        ("'--sout=file' is neither an absolute path nor an absolute URI with its scheme", True),
        [],
    )


async def test_a_command_not_accepted_is_refused() -> None:
    bus = Bus()
    result = await called(server(bus, nothing_but_seek), "launch", {})
    assert (text_of(result), bus.received) == (("VLC has no accepted command launch", True), [])


async def identity(client: Client) -> tuple[str, str | None] | None:
    async with client:
        info = client.server_info
    return None if info is None else (info.name, info.title)


async def test_the_server_is_named_after_the_tool() -> None:
    assert await identity(server(Bus())) == ("tool-vlc", "VLC")


HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "claude", "version": "0"}},
}


async def named_over_stdio(*requests: Mapping[str, object]) -> str:
    written = io.StringIO()
    commands = served_commands(SHEET, nothing_but_seek)
    bus = Bus()
    await serve_over_stdio(
        tool_server(name="tool-vlc", alias="VLC", commands=commands, runners=runners_of(bus, bus, bus)),
        stdin=anyio.wrap_file(io.StringIO("".join(f"{json.dumps(each)}\n" for each in requests))),
        stdout=anyio.wrap_file(written),
    )
    answer = cast("dict[str, dict[str, dict[str, str]]]", json.loads(written.getvalue().splitlines()[0]))
    return answer["result"]["serverInfo"]["name"]


async def test_the_server_answers_over_standard_input_and_output() -> None:
    assert await named_over_stdio(HANDSHAKE) == "tool-vlc"
