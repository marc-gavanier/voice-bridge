from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.serve_tools.domain.calls import (
        Launch,
        MethodCall,
        PropertyRead,
        PropertyWrite,
        Start,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    value: object


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    reason: str


type Outcome = Done | Failed


class Bus(Protocol):
    async def call(self, call: MethodCall, /) -> Outcome: ...
    async def read(self, read: PropertyRead, /) -> Outcome: ...
    async def write(self, write: PropertyWrite, /) -> Outcome: ...


class Launcher(Protocol):
    async def launch(self, launch: Launch, /) -> Outcome: ...


class Starter(Protocol):
    async def start(self, start: Start, /) -> Outcome: ...
