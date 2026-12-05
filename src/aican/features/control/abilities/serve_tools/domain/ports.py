from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
    from aican.features.control.domain.calls import Launch, Start
    from aican.features.control.domain.ports import Failed, Outcome


class Launcher(Protocol):
    async def launch(self, launch: Launch, /) -> Outcome: ...


class Starter(Protocol):
    async def start(self, start: Start, /) -> Outcome: ...


class Names(Protocol):
    async def presence(self, name: str, /) -> Presence | Failed: ...
    async def claimed(self, name: str, /) -> Outcome: ...


class Instance(Protocol):
    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome: ...
