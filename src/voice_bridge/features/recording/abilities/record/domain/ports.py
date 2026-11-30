from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.recording.domain.take import Take


class Audio(Protocol):
    @property
    def pcm(self) -> bytes: ...
    @property
    def at(self) -> float: ...


class Takes(Protocol):
    async def keep(self, take: Take, /) -> None: ...
