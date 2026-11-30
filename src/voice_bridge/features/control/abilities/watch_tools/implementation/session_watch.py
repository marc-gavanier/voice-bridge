import logging
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, cast

import anyio
from dbus_fast import DBusFastError, Message, MessageFlag, MessageType, Variant
from dbus_fast.aio import MessageBus

from voice_bridge.features.control.abilities.watch_tools.domain.watch import (
    NOTHING_SEEN,
    ReadStatus,
    Watch,
    Watched,
    owner_changed,
    running,
    status_changed,
    status_read,
    watched_name,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from anyio.abc import TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from voice_bridge.features.control.domain.running import Running

BUS: Final = "org.freedesktop.DBus"
BUS_PATH: Final = "/org/freedesktop/DBus"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class ToolWatch:
    tools: tuple[Watched, ...]
    watch: Watch = field(default=NOTHING_SEEN)

    def running(self) -> tuple[Running, ...]:
        return running(self.watch)

    def watches(self, name: str) -> bool:
        return watched_name(self.tools, name)

    def owner_changed(self, name: str, owner: str, *, fresh: bool) -> tuple[ReadStatus, ...]:
        self.watch, reads = owner_changed(self.watch, self.tools, name, owner, fresh=fresh)
        logger.info("watched tools: %s is %s", name, f"owned by {owner}" if owner else "gone")
        return reads

    def status_read(self, name: str, status: str, *, fresh: bool) -> None:
        self.watch = status_read(self.watch, name, status, fresh=fresh)

    def properties_changed(self, owner: str, path: str, interface: str, changed: dict[str, Variant]) -> None:
        activities = {tool.activity for tool in self.tools if tool.activity is not None}
        for activity in activities:
            if activity.interface == interface and activity.property in changed:
                status = cast("object", changed[activity.property].value)
                self.watch = status_changed(self.watch, owner, path, interface, str(status))


def _rules(tools: tuple[Watched, ...]) -> tuple[str, ...]:
    owners = tuple(
        f"type='signal',sender='{BUS}',interface='{BUS}',member='NameOwnerChanged',arg0namespace='{tool.destination}'"
        for tool in tools
    )
    interfaces = dict.fromkeys(tool.activity.interface for tool in tools if tool.activity is not None)
    changes = tuple(
        f"type='signal',interface='{PROPERTIES}',member='PropertiesChanged',arg0='{interface}'"
        for interface in interfaces
    )
    return (*owners, *changes)


def _bus_call(member: str, signature: str = "", body: list[object] | None = None) -> Message:
    return Message(destination=BUS, path=BUS_PATH, interface=BUS, member=member, signature=signature, body=body or [])


def signal_handler(watch: ToolWatch, owners: MemoryObjectSendStream[tuple[str, str]]) -> Callable[[Message], None]:
    def handle(message: Message) -> None:
        if message.message_type is not MessageType.SIGNAL:
            return
        if (message.sender, message.interface, message.member) == (BUS, BUS, "NameOwnerChanged"):
            name, _, owner = cast("list[str]", message.body)
            owners.send_nowait((name, owner))
        elif (message.interface, message.member) == (PROPERTIES, "PropertiesChanged"):
            interface, changed, _ = cast("list[object]", message.body)
            changes = cast("dict[str, Variant]", changed)
            watch.properties_changed(message.sender or "", message.path or "", str(interface), changes)

    return handle


async def _answer(bus: MessageBus, message: Message) -> Message | None:
    reply = await bus.call(message)
    if reply.message_type is MessageType.ERROR:
        logger.info("watched tools: %s of %s refused (%s)", message.member, message.destination, reply.error_name)
        return None
    return reply


async def _read(bus: MessageBus, watch: ToolWatch, read: ReadStatus) -> None:
    message = Message(
        destination=read.name,
        path=read.path,
        interface=PROPERTIES,
        member="Get",
        signature="ss",
        body=[read.activity.interface, read.activity.property],
        flags=MessageFlag.NO_AUTOSTART,
    )
    reply = await _answer(bus, message)
    if reply is None:
        return
    (value,) = cast("list[Variant]", reply.body)
    watch.status_read(read.name, str(cast("object", value.value)), fresh=read.fresh)


async def _owner(bus: MessageBus, name: str) -> str:
    reply = await _answer(bus, _bus_call("GetNameOwner", "s", [name]))
    return "" if reply is None else cast("list[str]", reply.body)[0]


async def _listed(bus: MessageBus, watch: ToolWatch) -> tuple[ReadStatus, ...]:
    reply = await _answer(bus, _bus_call("ListNames"))
    names = [] if reply is None else cast("list[list[str]]", reply.body)[0]
    watched = [name for name in names if watch.watches(name)]
    reads = [read for name in watched for read in watch.owner_changed(name, await _owner(bus, name), fresh=False)]
    return tuple(reads)


async def _follow(
    bus: MessageBus, watch: ToolWatch, owners: MemoryObjectReceiveStream[tuple[str, str]], reads: tuple[ReadStatus, ...]
) -> None:
    for read in reads:
        await _read(bus, watch, read)
    async for name, owner in owners:
        for read in watch.owner_changed(name, owner, fresh=True):
            await _read(bus, watch, read)


async def _connected(address: str | None) -> MessageBus | None:
    try:
        return await MessageBus(bus_address=address).connect()
    except (OSError, DBusFastError, ValueError) as error:
        logger.warning("watched tools: off, the session bus cannot be reached (%s)", error)
        return None


async def _until_gone(bus: MessageBus) -> None:
    try:
        await bus.wait_for_disconnect()
    except (OSError, EOFError, DBusFastError) as error:
        logger.warning("watched tools: off, the session bus went away (%r)", error)


async def watch_tools(
    watch: ToolWatch, *, address: str | None, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED
) -> None:
    bus = await _connected(address)
    if bus is None:
        task_status.started()
        return
    sending, receiving = anyio.create_memory_object_stream[tuple[str, str]](math.inf)
    try:
        bus.add_message_handler(signal_handler(watch, sending))
        for rule in _rules(watch.tools):
            _ = await _answer(bus, _bus_call("AddMatch", "s", [rule]))
        reads = await _listed(bus, watch)
        task_status.started()
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(_follow, bus, watch, receiving, reads)
            await _until_gone(bus)
            tasks.cancel_scope.cancel()
    finally:
        bus.disconnect()
        sending.close()
        receiving.close()
