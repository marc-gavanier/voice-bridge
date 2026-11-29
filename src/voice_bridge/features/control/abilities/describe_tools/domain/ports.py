from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, Sheet
    from voice_bridge.features.control.abilities.describe_tools.domain.tool import Tool


class CommandSource(Protocol):
    async def commands(self, tool: Tool, /) -> Attempt: ...


class Shelf(Protocol):
    def put(self, sheet: Sheet, /) -> str: ...
    def remove(self, alias: str, /) -> None: ...
