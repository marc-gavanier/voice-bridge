import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    Unnamed,
    Unrunnable,
    recognized,
)
from voice_bridge.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Unaimed,
    aimed,
    remembered,
)
from voice_bridge.features.control.domain.calls import MethodCall, PropertyWrite
from voice_bridge.features.control.domain.ports import Done, Failed

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.recognize_orders.domain.ports import Grammar, Players
    from voice_bridge.features.control.domain.ports import Bus, Outcome

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class DirectOrders:
    grammar: Grammar
    tools: tuple[ToolCommands, ...]
    bus: Bus
    players: Players
    paused: frozenset[str] = frozenset()

    def recognize(self, text: str) -> Recognition:
        recognition = recognized(text, self.grammar(text), self.tools)
        match recognition:
            case Order(alias=alias, command=command):
                logger.info("direct order: %r is %s of %s", text, command, alias)
            case Unrunnable(alias=alias, intent=intent, reason=reason):
                logger.info("direct order: %r asks %s of %s, which cannot run: %s", text, intent, alias, reason)
            case Unnamed(intent=intent):
                logger.info("direct order: %r is %s without the name of a tool", text, intent)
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

    async def run_unnamed(self, unnamed: Unnamed) -> str | None:
        aim = aimed(unnamed, self.players(), self.paused, self.tools)
        if isinstance(aim, Unaimed):
            logger.info("direct order: %s reaches no tool: %s", unnamed.intent, aim.reason)
            return aim.reason
        outcomes = [(order, await self.run(order)) for order in aim.orders]
        done = frozenset(order.call.action.destination for order, outcome in outcomes if isinstance(outcome, Done))
        self.paused = remembered(unnamed, self.paused, done)
        logger.info("direct order: %s reached %s", unnamed.intent, ", ".join(sorted(done)) or "no tool")
        failures = [
            *(f"{refusal.alias}: {refusal.reason}" for refusal in aim.refusals),
            *(f"{order.alias}: {outcome.reason}" for order, outcome in outcomes if isinstance(outcome, Failed)),
        ]
        return "; ".join(failures) or None
