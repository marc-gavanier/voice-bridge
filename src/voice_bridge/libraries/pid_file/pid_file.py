import fcntl
import os
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path


@dataclass(frozen=True, slots=True, kw_only=True)
class Running:
    pid: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Absent:
    path: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class Stale:
    path: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class Unnamed:
    path: Path


type Holder = Running | Absent | Stale | Unnamed


@dataclass(frozen=True, slots=True, kw_only=True)
class Written:
    path: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class Taken:
    path: Path
    holder: Holder


def _named(content: str, path: Path) -> Running | Unnamed:
    text = content.strip()
    return Running(pid=int(text)) if text.isdigit() else Unnamed(path=path)


def holder(path: Path) -> Holder:
    try:
        stream = path.open(encoding="utf-8")
    except FileNotFoundError:
        return Absent(path=path)
    with stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return _named(stream.read(), path)
        return Stale(path=path)


@contextmanager
def written(path: Path) -> Generator[Written | Taken]:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield Taken(path=path, holder=holder(path))
            return
        _ = stream.seek(0)
        _ = stream.truncate()
        _ = stream.write(f"{os.getpid()}\n")
        stream.flush()
        try:
            yield Written(path=path)
        finally:
            path.unlink(missing_ok=True)
