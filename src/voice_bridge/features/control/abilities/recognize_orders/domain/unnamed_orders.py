from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Aim,
    Intent,
    Order,
    ToolCommands,
    Unnamed,
    Unrunnable,
    named_order,
    standard_order,
)

if TYPE_CHECKING:
    from voice_bridge.features.control.domain.running import Running


@dataclass(frozen=True, slots=True, kw_only=True)
class Aimed:
    orders: tuple[Order, ...]
    refusals: tuple[Unrunnable, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unaimed:
    intent: str
    reason: str


def _aim(intent: str) -> Aim:
    order = standard_order(intent)
    return Aim.NAMED if order is None else order.aim


def _latest(active: tuple[Running, ...]) -> tuple[Running, ...] | str:
    ranked = tuple((each.rank, each) for each in active if each.rank is not None)
    if len(active) == 1:
        return active
    if not ranked:
        aliases = ", ".join(each.alias for each in active)
        return f"several tools are active, none started since the bridge watches: {aliases}"
    return (max(ranked, key=lambda pair: pair[0])[1],)


def _targets(aim: Aim, running: tuple[Running, ...], paused: frozenset[str]) -> tuple[Running, ...] | str:
    active = tuple(each for each in running if each.active)
    match aim:
        case Aim.EVERY_ACTIVE:
            return active or "no tool is active"
        case Aim.PAUSED_BY_THE_BRIDGE:
            resumed = tuple(each for each in running if each.name in paused and not each.active)
            return resumed or "the bridge paused no tool that is still paused"
        case Aim.LATEST_ACTIVE:
            return _latest(active) if active else "no tool is active"
        case _:
            return "this order needs the name of a tool"


def _on(order: Order, name: str) -> Order:
    return replace(order, call=replace(order.call, action=replace(order.call.action, destination=name)))


def aimed(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str], tools: tuple[ToolCommands, ...]
) -> Aimed | Unaimed:
    targets = _targets(_aim(unnamed.intent), running, paused)
    if isinstance(targets, str):
        return Unaimed(intent=unnamed.intent, reason=targets)
    intent = Intent(name=unnamed.intent, tool=None, slots=unnamed.slots)
    found = tuple((target, named_order(intent, target.alias, tools)) for target in targets)
    return Aimed(
        orders=tuple(_on(order, target.name) for target, order in found if isinstance(order, Order)),
        refusals=tuple(order for _, order in found if isinstance(order, Unrunnable)),
    )


def remembered(unnamed: Unnamed, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    match _aim(unnamed.intent):
        case Aim.EVERY_ACTIVE:
            return paused | done
        case Aim.PAUSED_BY_THE_BRIDGE:
            return paused - done
        case _:
            return paused
