from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.take_orders.domain.orders import Notification


class Bridge(Protocol):
    def cut(self) -> None: ...
    def notify(self, notification: Notification, /) -> None: ...
