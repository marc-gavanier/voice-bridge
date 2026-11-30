import re
from dataclasses import dataclass
from typing import Final

from voice_bridge.features.control.domain.action import Action, DbusMethod, DbusProperty
from voice_bridge.features.control.domain.calls import MethodCall, PropertyWrite

NOT_WORDS: Final = re.compile(r"[^\w]+")
WORD_START: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


@dataclass(frozen=True, slots=True, kw_only=True)
class Level:
    slot: str
    scale: float


@dataclass(frozen=True, slots=True, kw_only=True)
class StandardOrder:
    intent: str | None
    command: str
    undoable: bool
    level: Level | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Standard:
    interface: str
    domain: str
    orders: tuple[StandardOrder, ...]


def _method(intent: str | None, member: str, *, undoable: bool) -> StandardOrder:
    return StandardOrder(intent=intent, command=member, undoable=undoable, level=None)


STANDARDS: Final = (
    Standard(
        interface="org.mpris.MediaPlayer2.Player",
        domain="media_player",
        orders=(
            _method("HassMediaPause", "Pause", undoable=True),
            _method("HassMediaUnpause", "Play", undoable=True),
            _method(None, "PlayPause", undoable=True),
            _method("HassMediaNext", "Next", undoable=True),
            _method("HassMediaPrevious", "Previous", undoable=True),
            StandardOrder(
                intent="HassSetVolume",
                command="Volume.Set",
                undoable=True,
                level=Level(slot="volume_level", scale=0.01),
            ),
            _method("stop", "Stop", undoable=False),
        ),
    ),
    Standard(
        interface="org.mpris.MediaPlayer2",
        domain="media_player",
        orders=(_method("quit", "Quit", undoable=False),),
    ),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    action: Action


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCommands:
    alias: str
    commands: tuple[Command, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Named:
    alias: str
    domains: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Intent:
    name: str
    tool: str
    slots: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    alias: str
    command: str
    call: MethodCall | PropertyWrite
    undoable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Unrunnable:
    alias: str
    intent: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAnOrder:
    pass


type Recognition = Order | Unrunnable | NotAnOrder


def words_of(text: str) -> str:
    return " ".join(NOT_WORDS.sub(" ", WORD_START.sub(" ", text)).lower().split())


def _standard_orders() -> dict[str | None, tuple[Standard, StandardOrder]]:
    return {order.intent: (standard, order) for standard in STANDARDS for order in standard.orders if order.intent}


def _undoable(name: str) -> bool:
    return any(
        f"{standard.interface}.{order.command}" == name and order.undoable
        for standard in STANDARDS
        for order in standard.orders
    )


def _by_title(text: str, tools: tuple[ToolCommands, ...]) -> Order | None:
    said = words_of(text)
    return next(
        (
            Order(
                alias=tool.alias,
                command=command.name,
                call=MethodCall(action=command.action, values=()),
                undoable=_undoable(command.name),
            )
            for tool in tools
            for command in tool.commands
            if isinstance(command.action, DbusMethod)
            and not command.action.signature
            and words_of(f"{tool.alias} {command.title}") == said
        ),
        None,
    )


def _call(action: Action, order: StandardOrder, intent: Intent) -> MethodCall | PropertyWrite | str:
    match action, order.level:
        case DbusMethod(), None:
            return MethodCall(action=action, values=())
        case DbusProperty(), Level(slot=slot, scale=scale):
            heard = dict(intent.slots)
            if slot not in heard:
                return f"{slot} was not heard"
            return PropertyWrite(action=action, value=heard[slot] * scale)
        case _:
            return f"{intent.tool} does not run {intent.name} as the standard says"


def _by_intent(intent: Intent, tools: tuple[ToolCommands, ...]) -> Order | Unrunnable:
    def unrunnable(reason: str) -> Unrunnable:
        return Unrunnable(alias=intent.tool, intent=intent.name, reason=reason)

    tool = next((each for each in tools if each.alias == intent.tool), None)
    standard = _standard_orders().get(intent.name)
    if tool is None:
        return unrunnable(f"no tool is named {intent.tool}")
    if standard is None:
        return unrunnable(f"no standard order is {intent.name}")
    interface, order = standard
    name = f"{interface.interface}.{order.command}"
    command = next((each for each in tool.commands if each.name == name), None)
    if command is None:
        return unrunnable(f"{tool.alias} has no accepted command {name}")
    call = _call(command.action, order, intent)
    if isinstance(call, str):
        return unrunnable(call)
    return Order(alias=tool.alias, command=name, call=call, undoable=order.undoable)


def recognized(text: str, intent: Intent | None, tools: tuple[ToolCommands, ...]) -> Recognition:
    titled = _by_title(text, tools)
    if titled is not None:
        return titled
    if intent is None:
        return NotAnOrder()
    return _by_intent(intent, tools)


def _domains(tool: ToolCommands) -> tuple[str, ...]:
    interfaces = {command.name.rpartition(".")[0] for command in tool.commands}
    return tuple(dict.fromkeys(standard.domain for standard in STANDARDS if standard.interface in interfaces))


def names_of(tools: tuple[ToolCommands, ...]) -> tuple[Named, ...]:
    return tuple(Named(alias=tool.alias, domains=_domains(tool)) for tool in tools)


def standard_domains() -> dict[str, str]:
    return {order.intent: standard.domain for standard in STANDARDS for order in standard.orders if order.intent}
