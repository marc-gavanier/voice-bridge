import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from voice_bridge.features.control.domain.action import Action, DbusMethod, DbusProperty, DesktopLaunch, ProgramLaunch
from voice_bridge.features.control.domain.values import is_listing, texts_of

if TYPE_CHECKING:
    from collections.abc import Mapping

PULSE_SINK: Final = "PULSE_SINK"
ABSOLUTE_URI: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:.+", re.DOTALL)
SINGLE: Final = frozenset({"file", "uri"})


@dataclass(frozen=True, slots=True, kw_only=True)
class MethodCall:
    action: DbusMethod
    values: tuple[object, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PropertyRead:
    action: DbusProperty


@dataclass(frozen=True, slots=True, kw_only=True)
class PropertyWrite:
    action: DbusProperty
    value: object


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    action: DesktopLaunch
    targets: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Start:
    action: ProgramLaunch
    targets: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str


type Call = MethodCall | PropertyRead | PropertyWrite | Launch | Start


def environment_for(sink: str | None) -> dict[str, str]:
    return {} if sink is None else {PULSE_SINK: sink}


def served(action: Action) -> bool:
    return isinstance(action, DbusMethod | DbusProperty | DesktopLaunch | ProgramLaunch)


def target_refusal(target: object) -> str | None:
    if not isinstance(target, str):
        return f"{target!r} is not a path or an address"
    if "\0" in target:
        return f"{target!r} holds a NUL character"
    if target.startswith("/") or ABSOLUTE_URI.fullmatch(target):
        return None
    return f"{target!r} is neither an absolute path nor an absolute URI with its scheme"


def _unexpected(arguments: Mapping[str, object], required: list[str], optional: tuple[str, ...]) -> Refused | None:
    missing = [name for name in required if name not in arguments]
    extra = sorted(name for name in arguments if name not in required and name not in optional)
    if missing:
        return Refused(reason=f"missing: {', '.join(missing)}")
    if extra:
        return Refused(reason=f"not taken: {', '.join(extra)}")
    return None


def _refused(targets: list[object] | tuple[object, ...]) -> Refused | None:
    refusals = [refusal for refusal in map(target_refusal, targets) if refusal is not None]
    return Refused(reason="; ".join(refusals)) if refusals else None


def _checked(action: DesktopLaunch, targets: list[object] | tuple[object, ...]) -> Launch | Refused:
    if targets and action.targets is None:
        return Refused(reason="this application is launched without files or addresses")
    if len(targets) > 1 and action.targets in SINGLE:
        return Refused(reason="this application takes one file or address at most")
    return _refused(targets) or Launch(action=action, targets=texts_of(targets) or ())


def _given(arguments: Mapping[str, object]) -> list[object] | tuple[object, ...] | Refused:
    unexpected = _unexpected(arguments, [], ("targets",))
    if unexpected is not None:
        return unexpected
    given = arguments.get("targets", [])
    return given if is_listing(given) else Refused(reason="targets is a list of paths or addresses")


def _launch(action: DesktopLaunch, arguments: Mapping[str, object]) -> Launch | Refused:
    given = _given(arguments)
    return given if isinstance(given, Refused) else _checked(action, given)


def _start(action: ProgramLaunch, arguments: Mapping[str, object]) -> Start | Refused:
    given = _given(arguments)
    if isinstance(given, Refused):
        return given
    return _refused(given) or Start(action=action, targets=texts_of(given) or ())


def _required(schema: Mapping[str, object]) -> list[str]:
    required = schema.get("required")
    return [each for each in required if isinstance(each, str)] if is_listing(required) else []


def call_of(action: Action, schema: Mapping[str, object], arguments: Mapping[str, object]) -> Call | Refused:
    match action:
        case DbusMethod(returns=""):
            names = _required(schema)
            unexpected = _unexpected(arguments, names, ())
            return unexpected or MethodCall(action=action, values=tuple(arguments[name] for name in names))
        case DbusProperty(operation="get"):
            return _unexpected(arguments, [], ()) or PropertyRead(action=action)
        case DbusProperty():
            return _unexpected(arguments, ["value"], ()) or PropertyWrite(action=action, value=arguments["value"])
        case DesktopLaunch():
            return _launch(action, arguments)
        case ProgramLaunch():
            return _start(action, arguments)
        case _:
            return Refused(reason="this command is not run by the bridge")
