from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable


class Capture(Protocol):
    async def __call__(self, hear: Callable[[bytes], None], /) -> None: ...


class Speaker(Protocol):
    def play(self, pcm: bytes) -> None: ...


class Sounded(Protocol):
    def __call__(self, at: float, /) -> None: ...
