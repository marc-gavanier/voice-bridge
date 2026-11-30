from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import httpx
import pytest

from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable
from voice_bridge.features.control.implementation.documents import (
    HttpsFetch,
    LinkedDocuments,
    data_directories,
)

pytestmark = pytest.mark.anyio

SPEC: Final = "https://gitlab.example.org/mpris/spec/org.mpris.MediaPlayer2.xml"
XML: Final = b"<node><interface name='org.mpris.MediaPlayer2'/></node>"


@dataclass(slots=True)
class Server:
    answers: dict[str, bytes]
    asked: list[str] = field(default_factory=list[str])

    async def __call__(self, url: str, /) -> bytes:
        self.asked.append(url)
        if url not in self.answers:
            message = f"{url} not found"
            raise httpx.HTTPError(message)
        return self.answers[url]


def documents(server: Server, *directories: Path) -> LinkedDocuments:
    return LinkedDocuments(fetch=server, directories=directories)


async def test_a_linked_description_is_fetched() -> None:
    assert await documents(Server({SPEC: XML})).description(SPEC) == XML


async def test_a_description_is_fetched_once_per_run() -> None:
    server = Server({SPEC: XML})
    linked = documents(server)
    _ = await linked.description(SPEC)
    _ = await linked.description(SPEC)
    assert server.asked == [SPEC]


async def test_a_description_that_cannot_be_fetched_says_why() -> None:
    assert await documents(Server({})).description(SPEC) == Unreadable(reason=f"{SPEC}: {SPEC} not found")


async def test_a_failed_fetch_is_not_tried_again_in_the_same_run() -> None:
    server = Server({})
    linked = documents(server)
    _ = await linked.description(SPEC)
    _ = await linked.description(SPEC)
    assert server.asked == [SPEC]


async def test_a_local_description_is_read_from_its_file(tmp_path: Path) -> None:
    path = tmp_path / "spec.xml"
    _ = path.write_bytes(XML)
    assert await documents(Server({})).description(str(path)) == XML


async def test_a_local_description_may_start_from_the_home() -> None:
    missing = Path.home() / "voice-bridge-no-such-spec.xml"
    assert await documents(Server({})).description("~/voice-bridge-no-such-spec.xml") == Unreadable(
        reason=f"~/voice-bridge-no-such-spec.xml: [Errno 2] No such file or directory: '{missing}'"
    )


async def test_a_missing_local_description_is_unreadable(tmp_path: Path) -> None:
    assert isinstance(await documents(Server({})).description(str(tmp_path / "absent.xml")), Unreadable)


async def test_a_local_description_too_large_is_unreadable(tmp_path: Path) -> None:
    path = tmp_path / "spec.xml"
    _ = path.write_bytes(XML)
    linked = LinkedDocuments(fetch=Server({}), directories=(), largest=4)
    assert await linked.description(str(path)) == Unreadable(reason=f"{path}: larger than 4 bytes")


def installed(directory: Path, desktop: str, content: bytes) -> Path:
    path = directory / "applications" / f"{desktop}.desktop"
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_bytes(content)
    return path


def test_a_desktop_entry_is_found_in_the_applications_of_a_data_directory(tmp_path: Path) -> None:
    path = installed(tmp_path / "share", "vlc", b"[Desktop Entry]\n")
    assert documents(Server({}), tmp_path / "home", tmp_path / "share").desktop_file("vlc") == DesktopFile(
        path=str(path), content=b"[Desktop Entry]\n"
    )


def test_the_first_data_directory_holding_the_entry_wins(tmp_path: Path) -> None:
    path = installed(tmp_path / "home", "vlc", b"mine")
    _ = installed(tmp_path / "share", "vlc", b"system")
    assert documents(Server({}), tmp_path / "home", tmp_path / "share").desktop_file("vlc") == DesktopFile(
        path=str(path), content=b"mine"
    )


def test_an_entry_installed_nowhere_is_not_found(tmp_path: Path) -> None:
    assert documents(Server({}), tmp_path).desktop_file("vlc") is None


def test_the_data_directories_follow_the_xdg_variables(tmp_path: Path) -> None:
    environment = {"XDG_DATA_HOME": "/home/me/data", "XDG_DATA_DIRS": "/opt/share::/usr/share"}
    assert data_directories(environment, tmp_path) == (Path("/home/me/data"), Path("/opt/share"), Path("/usr/share"))


def test_the_data_directories_default_to_the_specification(tmp_path: Path) -> None:
    assert data_directories({}, tmp_path) == (
        tmp_path / ".local/share",
        Path("/usr/local/share"),
        Path("/usr/share"),
    )


def answering(content: bytes, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _request: httpx.Response(status, content=content))


async def test_https_gives_the_content_of_the_document() -> None:
    assert await HttpsFetch(timeout=5.0, transport=answering(XML))(SPEC) == XML


async def test_an_error_status_is_a_failure() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        _ = await HttpsFetch(timeout=5.0, transport=answering(b"", status=404))(SPEC)


async def test_a_document_larger_than_allowed_is_refused() -> None:
    with pytest.raises(ValueError, match="larger than 4 bytes"):
        _ = await HttpsFetch(timeout=5.0, largest=4, transport=answering(XML))(SPEC)


def redirecting(request: httpx.Request) -> httpx.Response:
    if request.url.scheme == "https":
        return httpx.Response(302, headers={"Location": "http://gitlab.example.org/spec.xml"})
    return httpx.Response(200, content=XML)


async def test_a_redirect_outside_https_is_refused() -> None:
    with pytest.raises(ValueError, match=r"redirected outside https, to http://gitlab\.example\.org/spec\.xml"):
        _ = await HttpsFetch(timeout=5.0, transport=httpx.MockTransport(redirecting))(SPEC)
