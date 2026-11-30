import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from voice_bridge.features.control.domain.action import Action, DbusMethod, DbusProperty, DesktopLaunch
from voice_bridge.features.control.domain.values import is_listing, texts_of

if TYPE_CHECKING:
    from collections.abc import Mapping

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
class Refused:
    reason: str


type Call = MethodCall | PropertyRead | PropertyWrite | Launch


def served(action: Action) -> bool:
    return isinstance(action, DbusMethod | DbusProperty | DesktopLaunch)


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


def _checked(action: DesktopLaunch, targets: list[object] | tuple[object, ...]) -> Launch | Refused:
    if targets and action.targets is None:
        return Refused(reason="this application is launched without files or addresses")
    if len(targets) > 1 and action.targets in SINGLE:
        return Refused(reason="this application takes one file or address at most")
    refusals = [refusal for refusal in map(target_refusal, targets) if refusal is not None]
    if refusals:
        return Refused(reason="; ".join(refusals))
    return Launch(action=action, targets=texts_of(targets) or ())


def _launch(action: DesktopLaunch, arguments: Mapping[str, object]) -> Launch | Refused:
    unexpected = _unexpected(arguments, [], ("targets",))
    if unexpected is not None:
        return unexpected
    given = arguments.get("targets", [])
    if not is_listing(given):
        return Refused(reason="targets is a list of paths or addresses")
    return _checked(action, given)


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
        case _:
            return Refused(reason="this command is not run by the bridge")
