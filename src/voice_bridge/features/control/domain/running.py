from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Running:
    alias: str
    name: str
    active: bool
    rank: int | None
