import hashlib
from pathlib import Path

import pytest

from voice_bridge.features.control.abilities.authorize_tools.implementation.program_files import ProgramFiles
from voice_bridge.features.control.domain.tool import McpServer, Tool


def program(directory: Path, name: str, content: bytes) -> Path:
    path = directory / name
    _ = path.write_bytes(content)
    path.chmod(0o755)
    return path


def digest(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def on_path(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    monkeypatch.setenv("PATH", str(directory))


def test_a_command_is_known_by_the_digest_of_its_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    assert ProgramFiles().fingerprint(Tool(alias="chrono", command="chrono")) == f"command={digest(b'one')}"


def test_a_link_is_followed_to_the_file_it_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = program(tmp_path, "chrono-1.2", b"one")
    (tmp_path / "chrono").symlink_to(target)
    on_path(monkeypatch, tmp_path)
    assert ProgramFiles().fingerprint(Tool(alias="chrono", command="chrono")) == f"command={digest(b'one')}"


def test_an_mcp_server_is_known_by_the_digest_of_its_program(tmp_path: Path) -> None:
    server = program(tmp_path, "serve", b"two")
    tool = Tool(alias="chrono", mcp=McpServer(command=str(server), args=("mcp",)))
    assert ProgramFiles().fingerprint(tool) == f"mcp={digest(b'two')}"


def test_a_tool_with_both_is_known_by_both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    tool = Tool(alias="chrono", command="chrono", mcp=McpServer(command="chrono"))
    assert ProgramFiles().fingerprint(tool) == f"command={digest(b'one')};mcp={digest(b'one')}"


def test_a_program_not_found_has_no_fingerprint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    on_path(monkeypatch, tmp_path)
    assert ProgramFiles().fingerprint(Tool(alias="chrono", command="chrono")) is None


def test_an_application_on_the_bus_has_no_fingerprint() -> None:
    assert ProgramFiles().fingerprint(Tool(alias="vlc", dbus="org.mpris.MediaPlayer2.vlc")) is None
