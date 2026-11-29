from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt
    from voice_bridge.features.control.domain.tool import Tool


class CommandSource(Protocol):
    async def commands(self, tool: Tool, /) -> Attempt: ...
