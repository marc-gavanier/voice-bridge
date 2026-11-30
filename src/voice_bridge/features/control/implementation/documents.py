import os
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import httpx

from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable

type Fetch = Callable[[str], Awaitable[bytes]]

SECURE: Final = "https"
LARGEST_DOCUMENT: Final = 1 << 20
DATA_HOME: Final = Path(".local/share")
DATA_DIRECTORIES: Final = "/usr/local/share:/usr/share"


class DocumentTooLargeError(ValueError):
    def __init__(self, largest: int) -> None:
        super().__init__(f"larger than {largest} bytes")


class InsecureRedirectError(ValueError):
    def __init__(self, url: httpx.URL) -> None:
        super().__init__(f"redirected outside https, to {url}")


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpsFetch:
    timeout: float
    largest: int = LARGEST_DOCUMENT
    transport: httpx.AsyncBaseTransport | None = None

    async def __call__(self, url: str, /) -> bytes:
        async with (
            httpx.AsyncClient(timeout=self.timeout, follow_redirects=True, transport=self.transport) as client,
            client.stream("GET", url) as response,
        ):
            if response.url.scheme != SECURE:
                raise InsecureRedirectError(response.url)
            _ = response.raise_for_status()
            content = bytearray()
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > self.largest:
                    raise DocumentTooLargeError(self.largest)
            return bytes(content)


def _local(link: str, largest: int) -> bytes:
    with Path(link).expanduser().open("rb") as file:
        content = file.read(largest + 1)
    if len(content) > largest:
        raise DocumentTooLargeError(largest)
    return content


def data_directories(environment: Mapping[str, str], home: Path) -> tuple[Path, ...]:
    data_home = environment.get("XDG_DATA_HOME") or str(home / DATA_HOME)
    others = environment.get("XDG_DATA_DIRS") or DATA_DIRECTORIES
    return tuple(Path(each) for each in (data_home, *others.split(":")) if each)


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkedDocuments:
    fetch: Fetch
    directories: tuple[Path, ...] = field(default_factory=lambda: data_directories(os.environ, Path.home()))
    largest: int = LARGEST_DOCUMENT
    read: dict[str, bytes | Unreadable] = field(default_factory=dict[str, bytes | Unreadable])

    async def _read(self, link: str) -> bytes | Unreadable:
        try:
            return await self.fetch(link) if urlsplit(link).scheme == SECURE else _local(link, self.largest)
        except (OSError, ValueError, httpx.HTTPError) as error:
            return Unreadable(reason=f"{link}: {error}")

    async def description(self, link: str, /) -> bytes | Unreadable:
        if link not in self.read:
            self.read[link] = await self._read(link)
        return self.read[link]

    def desktop_file(self, desktop: str, /) -> DesktopFile | None:
        paths = (directory / "applications" / f"{desktop}.desktop" for directory in self.directories)
        for path in paths:
            try:
                return DesktopFile(path=str(path), content=_local(str(path), self.largest))
            except OSError, ValueError:
                continue
        return None
