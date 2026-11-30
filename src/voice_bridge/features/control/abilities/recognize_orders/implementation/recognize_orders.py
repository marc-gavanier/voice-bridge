import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    Unrunnable,
    recognized,
)
from voice_bridge.features.control.domain.calls import MethodCall, PropertyWrite

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.recognize_orders.domain.ports import Grammar
    from voice_bridge.features.control.domain.ports import Bus, Outcome

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class DirectOrders:
    grammar: Grammar
    tools: tuple[ToolCommands, ...]
    bus: Bus

    def recognize(self, text: str) -> Recognition:
        recognition = recognized(text, self.grammar(text), self.tools)
        match recognition:
            case Order(alias=alias, command=command):
                logger.info("direct order: %r is %s of %s", text, command, alias)
            case Unrunnable(alias=alias, intent=intent, reason=reason):
                logger.info("direct order: %r asks %s of %s, which cannot run: %s", text, intent, alias, reason)
            case NotAnOrder():
                pass
            case _:
                assert_never(recognition)
        return recognition

    async def run(self, order: Order) -> Outcome:
        match order.call:
            case MethodCall():
                return await self.bus.call(order.call)
            case PropertyWrite():
                return await self.bus.write(order.call)
            case _:
                assert_never(order.call)
