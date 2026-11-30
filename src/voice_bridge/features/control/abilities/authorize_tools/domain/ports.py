from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

    from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
        Choice,
        Decision,
        Fingerprint,
        Question,
        Signature,
    )
    from voice_bridge.features.control.domain.documents import DesktopFile, Unreadable
    from voice_bridge.features.control.domain.tool import Tool


class Consent(Protocol):
    def ask(self, question: Question, /) -> Decision | None: ...


class Draft(Protocol):
    @property
    def commands(self) -> tuple[Signature, ...]: ...
    @property
    def tried(self) -> str: ...
    def keep(self) -> str | None: ...


class Sheets(Protocol):
    async def draw_up(self, tool: Tool, /) -> Draft: ...
    def remove(self, alias: str, /) -> None: ...


class Ledger(Protocol):
    def load(self) -> Mapping[str, Choice]: ...
    def save(self, choices: Mapping[str, Choice], /) -> None: ...


class Programs(Protocol):
    async def fingerprint(self, tool: Tool, /) -> Fingerprint | Unreadable: ...


class Documents(Protocol):
    async def description(self, link: str, /) -> bytes | Unreadable: ...
    def desktop_file(self, desktop: str, /) -> DesktopFile | None: ...
