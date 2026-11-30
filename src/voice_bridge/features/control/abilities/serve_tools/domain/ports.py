from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.domain.calls import Launch, Start
    from voice_bridge.features.control.domain.ports import Outcome


class Launcher(Protocol):
    async def launch(self, launch: Launch, /) -> Outcome: ...


class Starter(Protocol):
    async def start(self, start: Start, /) -> Outcome: ...
