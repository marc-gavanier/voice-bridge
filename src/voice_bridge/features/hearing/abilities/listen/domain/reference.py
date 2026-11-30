import itertools
from dataclasses import dataclass
from typing import Final

SAMPLE_BYTES: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Alignment:
    rate: int
    delay: float
    jitter: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Piece:
    start: int
    pcm: bytes

    @property
    def end(self) -> int:
        return self.start + len(self.pcm) // SAMPLE_BYTES


@dataclass(frozen=True, slots=True, kw_only=True)
class Timeline:
    played: tuple[Piece, ...]
    played_end: int | None
    heard_end: int | None


NOTHING_PLAYED: Final = Timeline(played=(), played_end=None, heard_end=None)


def _samples(seconds: float, rate: int) -> int:
    return round(seconds * rate)


def laid(end: int | None, at: int, jitter: int) -> int:
    return at if end is None or at - end > jitter else end


def _window(pieces: tuple[Piece, ...], start: int, end: int) -> bytes:
    def placed(previous: tuple[int, bytes], piece: Piece) -> tuple[int, bytes]:
        cursor = previous[0]
        first = min(max(piece.start, cursor), end)
        last = max(min(piece.end, end), first)
        silence = bytes((first - cursor) * SAMPLE_BYTES)
        return last, silence + piece.pcm[(first - piece.start) * SAMPLE_BYTES : (last - piece.start) * SAMPLE_BYTES]

    pieces_laid = tuple(itertools.accumulate(pieces, placed, initial=(start, b"")))
    return b"".join(piece for _, piece in pieces_laid) + bytes((end - pieces_laid[-1][0]) * SAMPLE_BYTES)


def played(timeline: Timeline, pcm: bytes, at: float, alignment: Alignment) -> Timeline:
    moment = _samples(at, alignment.rate)
    piece = Piece(start=laid(timeline.played_end, moment, _samples(alignment.jitter, alignment.rate)), pcm=pcm)
    horizon = moment - _samples(alignment.delay, alignment.rate) - _samples(alignment.jitter, alignment.rate)
    kept = tuple(each for each in timeline.played if each.end > horizon)
    return Timeline(played=(*kept, piece), played_end=piece.end, heard_end=timeline.heard_end)


def heard(timeline: Timeline, pcm: bytes, at: float, alignment: Alignment) -> tuple[Timeline, bytes]:
    start = laid(timeline.heard_end, _samples(at, alignment.rate), _samples(alignment.jitter, alignment.rate))
    end = start + len(pcm) // SAMPLE_BYTES
    delay = _samples(alignment.delay, alignment.rate)
    kept = tuple(piece for piece in timeline.played if piece.end > end - delay)
    after = Timeline(played=kept, played_end=timeline.played_end, heard_end=end)
    return after, _window(timeline.played, start - delay, end - delay)
