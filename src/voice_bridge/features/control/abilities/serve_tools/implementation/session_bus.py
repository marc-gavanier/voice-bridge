import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from dbus_fast import (
    ArgDirection,
    DBusError,
    DBusFastError,
    MessageFlag,
    PropertyAccess,
    SignatureTree,
    Variant,
    introspection,
)
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from dbus_fast.signature import SignatureType

    from voice_bridge.features.control.abilities.serve_tools.domain.calls import (
        MethodCall,
        PropertyRead,
        PropertyWrite,
    )
    from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty

WORD_START: Final = re.compile(r"(.)([A-Z][a-z]+)")
CAMEL: Final = re.compile(r"([a-z0-9])([A-Z])")
INTEGERS: Final = {
    "y": (0, 2**8 - 1),
    "n": (-(2**15), 2**15 - 1),
    "q": (0, 2**16 - 1),
    "i": (-(2**31), 2**31 - 1),
    "u": (0, 2**32 - 1),
    "x": (-(2**63), 2**63 - 1),
    "t": (0, 2**64 - 1),
}
TEXTS: Final = frozenset("sog")
OBJECT_PATH: Final = re.compile(r"/|(/[A-Za-z0-9_]+)+")
NOT_RUNNING: Final = frozenset(
    {"org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner"}
)

type Proxied = Callable[..., Awaitable[object]]
type Run = Callable[[Proxied], Awaitable[object]]


class NotCarriedError(ValueError):
    def __init__(self, value: object, signature: str) -> None:
        super().__init__(f"{value!r} cannot be passed as the D-Bus type {signature}")


def snake_case(member: str) -> str:
    return CAMEL.sub(r"\1_\2", WORD_START.sub(r"\1_\2", member)).lower()


def _code(kind: SignatureType) -> str:
    return kind.token


def _refused(kind: SignatureType, value: object) -> NotCarriedError:
    return NotCarriedError(value, kind.signature)


def _variant(kind: SignatureType, value: object) -> object:
    match value:
        case bool():
            return Variant("b", value)
        case int():
            return Variant("x", value)
        case float():
            return Variant("d", value)
        case str():
            return Variant("s", value)
        case _:
            raise _refused(kind, value)


def _boolean(kind: SignatureType, value: object) -> object:
    if not isinstance(value, bool):
        raise _refused(kind, value)
    return value


def _integer(kind: SignatureType, value: object) -> object:
    lowest, highest = INTEGERS[_code(kind)]
    if isinstance(value, bool) or not isinstance(value, int) or not lowest <= value <= highest:
        raise _refused(kind, value)
    return value


def _double(kind: SignatureType, value: object) -> object:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _refused(kind, value)
    return float(value)


def _valid(code: str, text: str) -> bool:
    if "\0" in text:
        return False
    if code == "o":
        return OBJECT_PATH.fullmatch(text) is not None
    if code == "g":
        try:
            _ = SignatureTree(text)
        except DBusFastError, ValueError:
            return False
    return True


def _text(kind: SignatureType, value: object) -> object:
    if not isinstance(value, str) or not _valid(_code(kind), value):
        raise _refused(kind, value)
    return value


def _key(kind: SignatureType, text: str) -> object:
    code = _code(kind)
    try:
        key: object = int(text) if code in INTEGERS else float(text) if code == "d" else text
    except ValueError as error:
        raise _refused(kind, text) from error
    return dbus_value(kind, key)


def _array(kind: SignatureType, value: object) -> object:
    (item,) = kind.children
    if _code(item) == "{" and isinstance(value, dict):
        key, entry = item.children
        entries = cast("dict[str, object]", value)
        return {_key(key, name): dbus_value(entry, each) for name, each in entries.items()}
    if _code(item) != "{" and isinstance(value, list):
        return [dbus_value(item, each) for each in cast("list[object]", value)]
    raise _refused(kind, value)


def _members(value: object) -> list[object] | None:
    return cast("list[object]", value) if isinstance(value, list) else None


def _structure(kind: SignatureType, value: object) -> object:
    members = _members(value)
    if members is None or len(members) != len(kind.children):
        raise _refused(kind, value)
    return [dbus_value(member, each) for member, each in zip(kind.children, members, strict=True)]


type Converter = Callable[[SignatureType, object], object]

CONVERTERS: Final[dict[str, Converter]] = {
    "v": _variant,
    "b": _boolean,
    **dict.fromkeys(INTEGERS, _integer),
    "d": _double,
    **dict.fromkeys(TEXTS, _text),
    "a": _array,
    "(": _structure,
}


def dbus_value(kind: SignatureType, value: object) -> object:
    convert = CONVERTERS.get(_code(kind))
    if convert is None:
        raise _refused(kind, value)
    return convert(kind, value)


def json_value(value: object) -> object:
    match value:
        case Variant():
            return json_value(cast("object", value.value))
        case bytes():
            return list(value)
        case list() | tuple():
            return [json_value(each) for each in cast("list[object]", value)]
        case dict():
            return {str(key): json_value(each) for key, each in cast("dict[object, object]", value).items()}
        case _:
            return value


def _arguments(signature: str, direction: ArgDirection) -> list[introspection.Arg]:
    return [introspection.Arg(each, direction) for each in SignatureTree(signature).types]


def _method_node(action: DbusMethod) -> introspection.Node:
    method = introspection.Method(
        action.member,
        in_args=_arguments(action.signature, ArgDirection.IN),
        out_args=_arguments(action.returns, ArgDirection.OUT),
    )
    return introspection.Node(interfaces=[introspection.Interface(action.interface, methods=[method])])


def _property_node(action: DbusProperty) -> introspection.Node:
    access = PropertyAccess.READ if action.operation == "get" else PropertyAccess.WRITE
    prop = introspection.Property(action.property, action.signature, access)
    return introspection.Node(interfaces=[introspection.Interface(action.interface, properties=[prop])])


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionBus:
    timeout: float
    address: str | None = None

    async def _run(self, action: DbusMethod | DbusProperty, node: introspection.Node, member: str, run: Run) -> Outcome:
        try:
            with anyio.fail_after(self.timeout):
                bus = await MessageBus(bus_address=self.address).connect()
                try:
                    interface = bus.get_proxy_object(action.destination, action.path, node).get_interface(
                        node.interfaces[0].name
                    )
                    value = await run(cast("Proxied", getattr(interface, member)))
                finally:
                    bus.disconnect()
        except TimeoutError:
            return Failed(reason="no answer in time")
        except DBusError as error:
            if error.type in NOT_RUNNING:
                return Failed(reason="the application is not running: launch it first")
            return Failed(reason=f"{error.type}: {error.text}")
        except (OSError, EOFError, DBusFastError) as error:
            return Failed(reason=f"session bus unreachable: {error!r}")
        return Done(value=json_value(value))

    async def call(self, call: MethodCall, /) -> Outcome:
        action = call.action
        kinds = SignatureTree(action.signature).types
        try:
            values = [dbus_value(kind, value) for kind, value in zip(kinds, call.values, strict=True)]
        except ValueError as error:
            return Failed(reason=str(error))
        member = f"call_{snake_case(action.member)}"

        async def run(method: Proxied) -> object:
            return await method(*values, flags=MessageFlag.NO_AUTOSTART, unpack_variants=True)

        return await self._run(action, _method_node(action), member, run)

    async def read(self, read: PropertyRead, /) -> Outcome:
        action = read.action

        async def run(getter: Proxied) -> object:
            return await getter(flags=MessageFlag.NO_AUTOSTART, unpack_variants=True)

        member = f"get_{snake_case(action.property)}"
        return await self._run(action, _property_node(action), member, run)

    async def write(self, write: PropertyWrite, /) -> Outcome:
        action = write.action
        try:
            value = dbus_value(SignatureTree(action.signature).types[0], write.value)
        except ValueError as error:
            return Failed(reason=str(error))

        async def run(setter: Proxied) -> object:
            return await setter(value)

        member = f"set_{snake_case(action.property)}"
        return await self._run(action, _property_node(action), member, run)
