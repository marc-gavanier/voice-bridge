from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
    from aican.features.conversation.domain.turn_trace import Report, Understood


class Voice(Protocol):
    async def __call__(self, sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool: ...


class Recordings(Protocol):
    async def __call__(self, path: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool: ...


class Assistant(Protocol):
    async def prompt(self, prompt: Prompt, /) -> None: ...
    async def tell(self, text: str, /) -> None: ...
    async def close(self) -> None: ...


class Interpreter(Protocol):
    def __call__(self, words: str) -> Understood: ...


class Acknowledgement(Protocol):
    async def __call__(self, words: str) -> tuple[str, bytes] | None: ...


class Announcement(Protocol):
    def __call__(self, at_work: int) -> tuple[str, bytes] | None: ...


class VoiceLostWarning(Protocol):
    def __call__(self) -> tuple[str, bytes] | None: ...


class VoiceStartingNotice(Protocol):
    def __call__(self) -> tuple[str, bytes] | None: ...


class Speaker(Protocol):
    def play(self, pcm: bytes) -> None: ...
    def stop(self) -> None: ...


class SaidAloud(Protocol):
    def __call__(self, sentence: str, at: float, /) -> None: ...


class HoldMusic(Protocol):
    async def __call__(self) -> None: ...
    def fade(self) -> None: ...


class NotificationVoice(Protocol):
    async def __call__(self, sentence: str, /) -> bytes | None: ...


class ToolsRefusal(Protocol):
    def __call__(self) -> None: ...


class Orders(Protocol):
    async def run(self, words: str, /) -> str | None: ...


class Telemetry(Protocol):
    def __call__(self, report: Report, /) -> None: ...
