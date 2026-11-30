from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.speaking.abilities.mix.domain.played import Pause, Played


class Reference(Protocol):
    def __call__(self, played: Played, /) -> None: ...


class Pauses(Protocol):
    def __call__(self, pause: Pause, /) -> None: ...
