import logging
from typing import TYPE_CHECKING, Final, cast

import anyio
from dbus_fast import ArgDirection, DBusFastError, ErrorType, Message, MessageType, NameFlag, RequestNameReply
from dbus_fast.aio import MessageBus
from dbus_fast.introspection import Arg, Interface, Method, Node

from voice_bridge.features.control.abilities.take_orders.domain.orders import Notification, notification_of, reason

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from anyio.abc import TaskStatus

    from voice_bridge.features.control.abilities.take_orders.domain.ports import Bridge

NAME: Final = "io.github.marc_gavanier.VoiceBridge"
PATH: Final = "/io/github/marc_gavanier/VoiceBridge"
INTERFACE: Final = NAME
INTROSPECTABLE: Final = "org.freedesktop.DBus.Introspectable"
OWNED: Final = frozenset({RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER})

logger = logging.getLogger(__name__)


def interface() -> Interface:
    return Interface(
        INTERFACE,
        methods=[
            Method("Cut"),
            Method("Announce", in_args=[Arg("s", ArgDirection.IN, "sentence"), Arg("s", ArgDirection.IN, "kind")]),
        ],
    )


def description() -> str:
    node = Node(
        PATH,
        interfaces=[
            Interface(INTROSPECTABLE, methods=[Method("Introspect", out_args=[Arg("s", ArgDirection.OUT, "data")])]),
            Interface("org.freedesktop.DBus.Peer", methods=[Method("Ping")]),
            interface(),
        ],
    )
    return node.tostring()


def _cut(bridge: Bridge, message: Message) -> Message:
    bridge.cut()
    logger.info("local control: everything cut, as %s asked", message.sender)
    return Message.new_method_return(message)


def _announce(bridge: Bridge, expiries: Mapping[str, float], message: Message) -> Message:
    sentence, kind = cast("list[str]", message.body)
    match notification_of(sentence, kind, expiries):
        case Notification() as notification:
            bridge.notify(notification)
            logger.info("local control: a %s notification asked by %s: %r", kind, message.sender, notification.sentence)
            return Message.new_method_return(message)
        case refusal:
            logger.info("local control: a notification of %s refused: %s", message.sender, reason(refusal))
            return Message.new_error(message, f"{NAME}.Error.{type(refusal).__name__}", reason(refusal))


def _answer(bridge: Bridge, expiries: Mapping[str, float], message: Message) -> Message | None:
    called = (message.interface, message.member, message.signature)
    if called == (INTERFACE, "Cut", ""):
        return _cut(bridge, message)
    if called == (INTERFACE, "Announce", "ss"):
        return _announce(bridge, expiries, message)
    if called == (INTROSPECTABLE, "Introspect", ""):
        return Message.new_method_return(message, "s", [description()])
    if message.interface == INTERFACE:
        return Message.new_error(message, ErrorType.UNKNOWN_METHOD, f"{message.member}({message.signature})")
    return None


def answering(bridge: Bridge, expiries: Mapping[str, float]) -> Callable[[Message], Message | None]:
    def answer(message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL or message.path != PATH:
            return None
        logger.info("local control: %s.%s called by %s", message.interface, message.member, message.sender)
        return _answer(bridge, expiries, message)

    return answer


async def _connected(address: str | None) -> MessageBus | None:
    try:
        return await MessageBus(bus_address=address).connect()
    except (OSError, DBusFastError, ValueError) as error:
        logger.warning("local control is off: the session bus cannot be reached (%s)", error)
        return None


async def _until_gone(bus: MessageBus) -> None:
    try:
        await bus.wait_for_disconnect()
    except (OSError, EOFError, DBusFastError) as error:
        logger.warning("local control is off: the session bus went away (%r)", error)


async def take_orders(
    bridge: Bridge,
    expiries: Mapping[str, float],
    *,
    address: str | None,
    task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED,
) -> None:
    bus = await _connected(address)
    if bus is None:
        task_status.started()
        return
    try:
        bus.add_message_handler(answering(bridge, expiries))
        if await bus.request_name(NAME, NameFlag.DO_NOT_QUEUE) not in OWNED:
            logger.warning("local control is off: another program, maybe another bridge, owns %s", NAME)
            task_status.started()
            return
        logger.info("local control listens on the session bus as %s", NAME)
        task_status.started()
        await _until_gone(bus)
    finally:
        bus.disconnect()
