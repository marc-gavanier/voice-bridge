import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from voice_bridge.features.control.abilities.authorize_tools.implementation.program_files import ProgramFiles
from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable
from voice_bridge.features.control.domain.tool import McpServer, Tool

pytestmark = pytest.mark.anyio

SPEC = "https://example.org/org.mpris.MediaPlayer2.xml"
PLAYER_SPEC = "/home/me/org.mpris.MediaPlayer2.Player.xml"
ENTRY = DesktopFile(path="/usr/share/applications/vlc.desktop", content=b"[Desktop Entry]\n")


@dataclass(frozen=True, slots=True)
class Shelf:
    descriptions: Mapping[str, bytes | Unreadable] = field(default_factory=dict[str, bytes | Unreadable])
    entries: Mapping[str, DesktopFile] = field(default_factory=dict[str, DesktopFile])

    async def description(self, link: str, /) -> bytes | Unreadable:
        return self.descriptions[link]

    def desktop_file(self, desktop: str, /) -> DesktopFile | None:
        return self.entries.get(desktop)


def files(shelf: Shelf | None = None) -> ProgramFiles:
    return ProgramFiles(documents=shelf or Shelf())


def described(*links: str, desktop: str | None = None) -> Tool:
    return Tool(
        alias="vlc",
        dbus="org.mpris.MediaPlayer2.vlc",
        dbus_path="/",
        dbus_description=links,
        desktop=desktop,
        command=None,
        mcp=None,
        launch=(),
    )


def program(directory: Path, name: str, content: bytes) -> Path:
    path = directory / name
    _ = path.write_bytes(content)
    path.chmod(0o755)
    return path


def digest(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def on_path(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    monkeypatch.setenv("PATH", str(directory))


async def test_a_command_is_known_by_the_digest_of_its_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    assert (
        await files().fingerprint(
            Tool(
                alias="chrono",
                command="chrono",
                mcp=None,
                dbus=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            )
        )
        == f"command={digest(b'one')}"
    )


async def test_a_link_is_followed_to_the_file_it_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = program(tmp_path, "chrono-1.2", b"one")
    (tmp_path / "chrono").symlink_to(target)
    on_path(monkeypatch, tmp_path)
    assert (
        await files().fingerprint(
            Tool(
                alias="chrono",
                command="chrono",
                mcp=None,
                dbus=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            )
        )
        == f"command={digest(b'one')}"
    )


async def test_an_mcp_server_is_known_by_the_digest_of_its_program(tmp_path: Path) -> None:
    server = program(tmp_path, "serve", b"two")
    tool = Tool(
        alias="chrono",
        mcp=McpServer(command=str(server), args=("mcp",)),
        command=None,
        dbus=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert await files().fingerprint(tool) == f"mcp={digest(b'two')}"


async def test_a_tool_with_both_is_known_by_both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    tool = Tool(
        alias="chrono",
        command="chrono",
        mcp=McpServer(command="chrono", args=()),
        dbus=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    )
    assert await files().fingerprint(tool) == f"command={digest(b'one')};mcp={digest(b'one')}"


async def test_a_program_not_found_has_no_fingerprint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    on_path(monkeypatch, tmp_path)
    assert (
        await files().fingerprint(
            Tool(
                alias="chrono",
                command="chrono",
                mcp=None,
                dbus=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            )
        )
        is None
    )


async def test_an_application_on_the_bus_has_no_fingerprint() -> None:
    assert (
        await files().fingerprint(
            Tool(
                alias="vlc",
                dbus="org.mpris.MediaPlayer2.vlc",
                command=None,
                mcp=None,
                dbus_path=None,
                dbus_description=(),
                desktop=None,
                launch=(),
            )
        )
        is None
    )


async def test_a_described_tool_is_known_by_the_digests_of_its_descriptions() -> None:
    shelf = Shelf({SPEC: b"one", PLAYER_SPEC: b"two"})
    assert await files(shelf).fingerprint(described(SPEC, PLAYER_SPEC)) == (
        f"description={digest(b'one')},{digest(b'two')}"
    )


async def test_a_desktop_entry_joins_the_fingerprint() -> None:
    shelf = Shelf({SPEC: b"one"}, {"vlc": ENTRY})
    assert await files(shelf).fingerprint(described(SPEC, desktop="vlc")) == (
        f"description={digest(b'one')};desktop={digest(ENTRY.content)}"
    )


async def test_a_desktop_entry_installed_nowhere_leaves_the_fingerprint_without_it() -> None:
    shelf = Shelf({SPEC: b"one"})
    assert await files(shelf).fingerprint(described(SPEC, desktop="vlc")) == f"description={digest(b'one')}"


async def test_a_description_that_cannot_be_read_makes_the_fingerprint_unreadable() -> None:
    unread = Unreadable(reason=f"{SPEC}: connection refused")
    shelf = Shelf({SPEC: b"one", PLAYER_SPEC: unread})
    assert await files(shelf).fingerprint(described(SPEC, PLAYER_SPEC)) == unread


def launched(argv: tuple[str, ...]) -> Tool:
    return Tool(
        alias="vlc",
        dbus="org.mpris.MediaPlayer2.vlc",
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        command=None,
        mcp=None,
        launch=argv,
    )


async def test_a_launch_command_is_known_by_the_digest_of_its_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = program(tmp_path, "cvlc", b"three")
    on_path(monkeypatch, tmp_path)
    assert await files().fingerprint(launched(("cvlc", "--control", "dbus"))) == f"launch={digest(b'three')}"


async def test_a_launch_command_whose_program_is_missing_has_no_fingerprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_path(monkeypatch, tmp_path)
    assert await files().fingerprint(launched(("cvlc",))) is None
