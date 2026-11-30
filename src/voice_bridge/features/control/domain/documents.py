from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopFile:
    path: str
    content: bytes
