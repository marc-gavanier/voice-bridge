from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_signature import MalformedSignature, schema_of
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, NO_INPUT, Command, Hints, Json
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

STANDARD_INTERFACES: Final = "org.freedesktop.DBus."


@dataclass(frozen=True, slots=True, kw_only=True)
class Argument:
    name: str | None
    signature: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Method:
    name: str
    arguments: tuple[Argument, ...]
    returns: tuple[str, ...]
    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Property:
    name: str
    signature: str
    access: Literal["read", "write", "readwrite"]
    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Interface:
    name: str
    methods: tuple[Method, ...]
    properties: tuple[Property, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusObject:
    path: str
    interfaces: tuple[Interface, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Place:
    destination: str
    path: str
    interface: str


def _input(properties: Mapping[str, Json]) -> Mapping[str, Json]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _schema(signature: str) -> Json:
    match schema_of(signature):
        case MalformedSignature():
            return None
        case schema:
            return schema


def _method(place: _Place, method: Method) -> Command | None:
    properties = {
        argument.name or f"arg{index}": _schema(argument.signature) for index, argument in enumerate(method.arguments)
    }
    if None in properties.values() or any(_schema(each) is None for each in method.returns):
        return None
    return Command(
        name=f"{place.interface}.{method.name}",
        title=method.name,
        description=method.description,
        input_schema=_input(properties),
        action=DbusMethod(
            destination=place.destination,
            path=place.path,
            interface=place.interface,
            member=method.name,
            signature="".join(argument.signature for argument in method.arguments),
            returns="".join(method.returns),
        ),
        hints=NO_HINTS,
    )


def _property(place: _Place, prop: Property) -> Iterator[Command]:
    schema = _schema(prop.signature)
    if schema is None:
        return

    def action(operation: Literal["get", "set"]) -> DbusProperty:
        return DbusProperty(
            destination=place.destination,
            path=place.path,
            interface=place.interface,
            property=prop.name,
            signature=prop.signature,
            operation=operation,
        )

    if "read" in prop.access:
        yield Command(
            name=f"{place.interface}.{prop.name}.Get",
            title=prop.name,
            description=prop.description,
            hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None),
            action=action("get"),
            input_schema=NO_INPUT,
        )
    if "write" in prop.access:
        yield Command(
            name=f"{place.interface}.{prop.name}.Set",
            title=prop.name,
            description=prop.description,
            input_schema=_input({"value": schema}),
            action=action("set"),
            hints=NO_HINTS,
        )


def _interface(place: _Place, interface: Interface) -> Iterator[Command]:
    for method in interface.methods:
        command = _method(place, method)
        if command is not None:
            yield command
    for prop in interface.properties:
        yield from _property(place, prop)


def dbus_commands(destination: str, objects: Sequence[DbusObject]) -> tuple[Command, ...]:
    return tuple(
        command
        for each in objects
        for interface in each.interfaces
        if not interface.name.startswith(STANDARD_INTERFACES)
        for command in _interface(_Place(destination=destination, path=each.path, interface=interface.name), interface)
    )
