import itertools
from dataclasses import dataclass
from typing import Final

SAMPLE_BYTES: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Alignment:
    rate: int
    delay: float
    jitter: float
    history: float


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
    heard: tuple[Piece, ...]
    played_end: int | None
    heard_end: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Recent:
    heard: bytes
    played: bytes


NOTHING_PLAYED: Final = Timeline(played=(), heard=(), played_end=None, heard_end=None)


def _samples(seconds: float, rate: int) -> int:
    return round(seconds * rate)


def _kept_back(alignment: Alignment) -> int:
    return _samples(max(alignment.delay, alignment.history), alignment.rate)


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
    horizon = moment - _kept_back(alignment) - _samples(alignment.jitter, alignment.rate)
    kept = tuple(each for each in timeline.played if each.end > horizon)
    return Timeline(played=(*kept, piece), heard=timeline.heard, played_end=piece.end, heard_end=timeline.heard_end)


def heard(timeline: Timeline, pcm: bytes, at: float, alignment: Alignment) -> tuple[Timeline, bytes]:
    start = laid(timeline.heard_end, _samples(at, alignment.rate), _samples(alignment.jitter, alignment.rate))
    sound = Piece(start=start, pcm=pcm)
    delay = _samples(alignment.delay, alignment.rate)
    kept = tuple(piece for piece in timeline.played if piece.end > sound.end - _kept_back(alignment))
    history = sound.end - _samples(alignment.history, alignment.rate)
    kept_heard = tuple(piece for piece in (*timeline.heard, sound) if piece.end > history)
    after = Timeline(played=kept, heard=kept_heard, played_end=timeline.played_end, heard_end=sound.end)
    return after, _window(timeline.played, start - delay, sound.end - delay)


def recent(timeline: Timeline, heard_seconds: float, played_seconds: float, rate: int) -> Recent | None:
    if timeline.heard_end is None:
        return None
    end = timeline.heard_end
    return Recent(
        heard=_window(timeline.heard, end - _samples(heard_seconds, rate), end),
        played=_window(timeline.played, end - _samples(played_seconds, rate), end),
    )
