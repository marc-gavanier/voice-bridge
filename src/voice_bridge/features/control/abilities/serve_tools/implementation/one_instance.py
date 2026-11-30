from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import (
    AlreadyRunning,
    Launching,
    Opening,
    Step,
    Unopened,
    next_step,
)
from voice_bridge.features.control.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from voice_bridge.features.control.abilities.serve_tools.domain.ports import Names
    from voice_bridge.features.control.domain.action import Action
    from voice_bridge.features.control.domain.ports import Bus


def uri_of(target: str) -> str:
    return Path(target).as_uri() if target.startswith("/") else target


def _told(outcome: Outcome, strays: tuple[str, ...]) -> Outcome:
    if not strays:
        return outcome
    note = f"also running under {', '.join(strays)}, which the bridge does not drive"
    match outcome:
        case Failed(reason=reason):
            return Failed(reason=f"{reason}; {note}")
        case Done(value=None):
            return Done(value=f"done; {note}")
        case Done(value=value):
            return Done(value=f"{value}; {note}")
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True, kw_only=True)
class OneInstance:
    alias: str
    name: str
    actions: tuple[Action, ...]
    names: Names
    bus: Bus

    async def _taken(self, step: Step, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]]) -> Outcome:
        running = f"{self.alias} already runs under {self.name}"
        match step:
            case Launching():
                started = await start()
                return started if isinstance(started, Failed) else await self.names.claimed(self.name)
            case Opening(call=call):
                opened = await self.bus.call(call)
                said = f"{running}: opened {', '.join(targets)} in it, nothing started"
                return opened if isinstance(opened, Failed) else Done(value=said)
            case Unopened():
                listed = ", ".join(targets)
                return Failed(reason=f"{running} and none of its accepted commands opens {listed}: nothing started")
            case AlreadyRunning():
                return Done(value=f"{running}: nothing started")
            case _:
                assert_never(step)

    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome:
        presence = await self.names.presence(self.name)
        if isinstance(presence, Failed):
            return presence
        uris = tuple(map(uri_of, targets))
        step = next_step(self.name, owned=presence.owned, actions=self.actions, uris=uris)
        return _told(await self._taken(step, targets, start), presence.strays)
