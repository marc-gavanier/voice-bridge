import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from voice_bridge.features.control.abilities.describe_tools.domain.completion import Candidate

type Ask = Callable[[tuple[str, ...]], Awaitable[tuple[Candidate, ...] | None]]

WHOLE: Final = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    words: tuple[str, ...]
    description: str


def executable(command: str) -> Path | None:
    found = shutil.which(command)
    return None if found is None else Path(found).resolve()


def located(command: str | None, size: int) -> tuple[Path, bytes] | str:
    if command is None:
        return "no command declared"
    path = executable(command)
    if path is None:
        return "command not found"
    try:
        with path.open("rb") as file:
            return path, file.read(size)
    except OSError:
        return "command unreadable"


async def walk(ask: Ask, *, depth: int, largest: int) -> tuple[Entry, ...] | None:
    top = await ask(())
    if top is None:
        return None
    pending = [Entry(words=(each.word,), description=each.description) for each in top]
    entries: list[Entry] = []
    while pending and len(entries) < largest:
        entry = pending.pop(0)
        entries.append(entry)
        if len(entry.words) < depth:
            below = await ask(entry.words) or ()
            pending[0:0] = [Entry(words=(*entry.words, each.word), description=each.description) for each in below]
    return tuple(entries)
