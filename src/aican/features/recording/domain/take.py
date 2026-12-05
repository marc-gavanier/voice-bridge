import itertools
import re
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import PurePath
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from datetime import datetime

SAMPLE_BYTES: Final = 2
DAY: Final = re.compile(r"\d{4}-\d{2}-\d{2}")


class Stream(Enum):
    HEARD = "heard"
    PLAYED = "played"


@dataclass(frozen=True, slots=True, kw_only=True)
class Sound:
    stream: Stream
    pcm: bytes
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Take:
    stream: Stream
    sounds: tuple[Sound, ...]
    start: float
    last: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Cut:
    silence: float
    longest: float


def begin(sound: Sound) -> Take:
    return Take(stream=sound.stream, sounds=(sound,), start=sound.at, last=sound.at)


def extend(take: Take, sound: Sound) -> Take:
    return replace(take, sounds=(*take.sounds, sound), last=sound.at)


def longest_gap(take: Take) -> float:
    return max((later.at - earlier.at for earlier, later in itertools.pairwise(take.sounds)), default=0.0)


def _samples(seconds: float, rate: int) -> int:
    return round(seconds * rate) * SAMPLE_BYTES


def laid(take: Take, rate: int, jitter: float) -> bytes:
    def placed(previous: tuple[int, bytes], sound: Sound) -> tuple[int, bytes]:
        late = _samples(sound.at - take.start, rate) - previous[0]
        piece = (bytes(late) if late > _samples(jitter, rate) else b"") + sound.pcm
        return previous[0] + len(piece), piece

    return b"".join(piece for _, piece in itertools.accumulate(take.sounds, placed, initial=(0, b"")))


def is_over(take: Take, now: float, cut: Cut) -> bool:
    return now - take.last > cut.silence or now - take.start > cut.longest


def _with(ongoing: tuple[Take, ...], sound: Sound) -> tuple[Take, ...]:
    others = tuple(take for take in ongoing if take.stream is not sound.stream)
    same = tuple(extend(take, sound) for take in ongoing if take.stream is sound.stream)
    return (*others, *(same or (begin(sound),)))


def advance(
    ongoing: tuple[Take, ...], sound: Sound | None, now: float, cut: Cut
) -> tuple[tuple[Take, ...], tuple[Take, ...]]:
    finished = tuple(take for take in ongoing if is_over(take, now, cut))
    going = tuple(take for take in ongoing if not is_over(take, now, cut))
    return (going if sound is None else _with(going, sound)), finished


def file_name(take: Take, started: datetime) -> PurePath:
    return PurePath(
        f"{started:%Y-%m-%d}", f"{started:%H%M%S}.{started.microsecond // 1000:03d}-{take.stream.value}.wav"
    )


def expired(folders: tuple[str, ...], kept: int | None) -> tuple[str, ...]:
    days = sorted(folder for folder in folders if DAY.fullmatch(folder))
    return () if kept is None else tuple(days[: max(0, len(days) - kept)])
