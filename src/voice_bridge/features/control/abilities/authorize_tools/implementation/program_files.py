import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from voice_bridge.features.control.domain.documents import Unreadable

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import Fingerprint
    from voice_bridge.features.control.abilities.authorize_tools.domain.ports import Documents
    from voice_bridge.features.control.domain.tool import Tool


def _hashed(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _digest(command: str) -> str | None:
    found = shutil.which(command)
    if found is None:
        return None
    with Path(found).resolve().open("rb") as file:
        return f"sha256:{hashlib.file_digest(file, 'sha256').hexdigest()}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramFiles:
    documents: Documents

    async def _descriptions(self, links: tuple[str, ...]) -> str | Unreadable | None:
        contents = [await self.documents.description(link) for link in links]
        unread = next((each for each in contents if isinstance(each, Unreadable)), None)
        if unread is not None:
            return unread
        return ",".join(_hashed(each) for each in contents if isinstance(each, bytes)) or None

    def _desktop(self, desktop: str | None) -> str | None:
        found = None if desktop is None else self.documents.desktop_file(desktop)
        return None if found is None else _hashed(found.content)

    async def fingerprint(self, tool: Tool, /) -> Fingerprint | Unreadable:
        descriptions = await self._descriptions(tool.dbus_description)
        if isinstance(descriptions, Unreadable):
            return descriptions
        programs = {
            "command": tool.command,
            "mcp": None if tool.mcp is None else tool.mcp.command,
            "launch": tool.launch[0] if tool.launch else None,
        }
        digests = {name: _digest(command) for name, command in programs.items() if command is not None}
        found = {**digests, "description": descriptions, "desktop": self._desktop(tool.desktop)}
        return ";".join(f"{name}={digest}" for name, digest in found.items() if digest is not None) or None
