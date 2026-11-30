from typing import Protocol


class Voice(Protocol):
    async def __call__(self, sentence: str, /) -> bytes | None: ...
