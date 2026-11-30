from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.recording.domain.take import Take


class Takes(Protocol):
    async def keep(self, take: Take, /) -> None: ...
