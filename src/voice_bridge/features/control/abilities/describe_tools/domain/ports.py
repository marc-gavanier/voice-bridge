from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt
    from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable
    from voice_bridge.features.control.domain.tool import Tool


class CommandSource(Protocol):
    async def commands(self, tool: Tool, /) -> Attempt: ...


class Documents(Protocol):
    async def description(self, link: str, /) -> bytes | Unreadable: ...
    def desktop_file(self, desktop: str, /) -> DesktopFile | None: ...
