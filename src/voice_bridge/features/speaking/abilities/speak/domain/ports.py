from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


class SynthesisError(Exception):
    pass


class Effect(Protocol):
    def push(self, pcm: bytes, /) -> bytes: ...
    def end(self) -> bytes: ...


class PostProcessing(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def __call__(self, rate: int, /) -> Effect: ...


class Synthesis(Protocol):
    @property
    def fingerprint(self) -> str: ...
    async def whole(self, sentence: str, /) -> bytes: ...
    async def stream(self, sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> None: ...
    async def wait_until_ready(self) -> None: ...
