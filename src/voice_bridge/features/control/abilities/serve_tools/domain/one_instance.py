from dataclasses import dataclass
from typing import Final

from voice_bridge.features.control.domain.action import Action, DbusMethod
from voice_bridge.features.control.domain.calls import MethodCall

OPEN_URI: Final = ("org.mpris.MediaPlayer2.Player", "OpenUri", "s")
OPEN: Final = ("org.freedesktop.Application", "Open", "asa{sv}")


@dataclass(frozen=True, slots=True, kw_only=True)
class Presence:
    owned: bool
    strays: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Launching:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AlreadyRunning:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Opening:
    call: MethodCall


@dataclass(frozen=True, slots=True, kw_only=True)
class Unopened:
    uris: tuple[str, ...]


type Step = Launching | AlreadyRunning | Opening | Unopened

LAUNCHING: Final = Launching()
ALREADY_RUNNING: Final = AlreadyRunning()


def _opener(name: str, actions: tuple[Action, ...], standard: tuple[str, str, str]) -> DbusMethod | None:
    wanted = (name, *standard, "")
    found = (
        action
        for action in actions
        if isinstance(action, DbusMethod)
        and (action.destination, action.interface, action.member, action.signature, action.returns) == wanted
    )
    return next(found, None)


def _opening(name: str, actions: tuple[Action, ...], uris: tuple[str, ...]) -> MethodCall | None:
    open_uri = _opener(name, actions, OPEN_URI)
    if open_uri is not None and len(uris) == 1:
        return MethodCall(action=open_uri, values=uris)
    open_all = _opener(name, actions, OPEN)
    return None if open_all is None else MethodCall(action=open_all, values=(list(uris), {}))


def next_step(name: str, *, owned: bool, actions: tuple[Action, ...], uris: tuple[str, ...]) -> Step:
    if not owned:
        return LAUNCHING
    if not uris:
        return ALREADY_RUNNING
    call = _opening(name, actions, uris)
    return Unopened(uris=uris) if call is None else Opening(call=call)


def presence_of(name: str, names: tuple[str, ...], *, owned: bool) -> Presence:
    stray = f"{name}.instance"
    return Presence(owned=owned, strays=tuple(sorted(each for each in names if each.startswith(stray))))
