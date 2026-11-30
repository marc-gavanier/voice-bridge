from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast
from xml.etree.ElementTree import ParseError

import anyio
from dbus_fast import DBusError, DBusFastError, Message, MessageFlag, MessageType, introspection
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_commands import (
    Argument,
    DbusObject,
    Interface,
    Method,
    Property,
    dbus_commands,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, failed, listed

if TYPE_CHECKING:
    from voice_bridge.features.control.domain.tool import Tool

SOURCE: Final = "dbus"
INTROSPECTABLE: Final = "org.freedesktop.DBus.Introspectable"
NOT_RUNNING: Final = frozenset(
    {"org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner"}
)


def _interface(interface: introspection.Interface) -> Interface:
    return Interface(
        name=interface.name,
        methods=tuple(
            Method(
                name=method.name,
                arguments=tuple(
                    Argument(name=argument.name, signature=argument.type.signature) for argument in method.in_args
                ),
                returns=tuple(argument.type.signature for argument in method.out_args),
                description="",
            )
            for method in interface.methods
        ),
        properties=tuple(
            Property(name=prop.name, signature=prop.signature, access=prop.access.value, description="")
            for prop in interface.properties
        ),
    )


def _below(path: str, name: str) -> str:
    return f"{path.rstrip('/')}/{name}"


async def _introspect(bus: MessageBus, destination: str, path: str) -> introspection.Node:
    reply = await bus.call(
        Message(
            destination=destination,
            path=path,
            interface=INTROSPECTABLE,
            member="Introspect",
            flags=MessageFlag.NO_AUTOSTART,
        )
    )
    body = cast("list[object]", reply.body)
    if reply.message_type is MessageType.ERROR:
        raise DBusError(reply.error_name or "", str(body[0]) if body else "", reply)
    return introspection.Node.parse(str(body[0]))


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusIntrospection:
    timeout: float
    largest: int
    address: str | None = None

    async def _objects(self, destination: str) -> tuple[DbusObject, ...]:
        bus = await MessageBus(bus_address=self.address).connect()
        try:
            objects: list[DbusObject] = []
            pending = ["/"]
            while pending and len(objects) < self.largest:
                path = pending.pop(0)
                node = await _introspect(bus, destination, path)
                objects.append(DbusObject(path=path, interfaces=tuple(map(_interface, node.interfaces))))
                pending.extend(_below(path, child.name or "") for child in node.nodes)
            return tuple(objects)
        finally:
            bus.disconnect()

    async def commands(self, tool: Tool, /) -> Attempt:
        if tool.dbus is None:
            return failed(SOURCE, "no D-Bus name declared")
        try:
            with anyio.fail_after(self.timeout):
                objects = await self._objects(tool.dbus)
        except TimeoutError:
            return failed(SOURCE, "no answer in time")
        except DBusError as error:
            return failed(SOURCE, "not running" if error.type in NOT_RUNNING else f"refused: {error.type}")
        except (OSError, DBusFastError, ParseError) as error:
            return failed(SOURCE, f"bus unreachable or unreadable: {error}")
        return listed(SOURCE, dbus_commands(tool.dbus, objects))
