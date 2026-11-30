from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import Intent
    from voice_bridge.features.control.domain.running import Running


class Grammar(Protocol):
    def __call__(self, text: str, /) -> Intent | None: ...


class Players(Protocol):
    def __call__(self) -> tuple[Running, ...]: ...
