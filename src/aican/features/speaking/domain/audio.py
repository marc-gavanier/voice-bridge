from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioRefused:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioUnreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Audio:
    name: str
    frames: Iterator[bytes | AudioUnreadable]
    live: bool
