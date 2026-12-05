from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import av
import av.error
import av.filter
import numpy as np

from aican.libraries.audio.pcm import SAMPLE_BYTES

if TYPE_CHECKING:
    from collections.abc import Iterator

METHOD: Final = "atempo"
COMPRESSOR: Final = "acompressor"
NATURAL_PACE: Final = 1.0
PCM_FORMAT: Final = [("aformat", "sample_fmts=s16")]
FRAMES_PER_SECOND: Final = 50


def _frame(pcm: bytes, rate: int) -> av.AudioFrame:
    frame = av.AudioFrame.from_ndarray(np.frombuffer(pcm, dtype=np.int16).reshape(1, -1), format="s16", layout="mono")
    frame.sample_rate = rate
    return frame


def _pulled(graph: av.filter.Graph) -> Iterator[bytes]:
    while True:
        try:
            frame = graph.pull()
        except av.error.BlockingIOError, av.error.EOFError:
            return
        yield frame.to_ndarray().tobytes()


@dataclass(frozen=True, slots=True, kw_only=True)
class Unchanged:
    def push(self, pcm: bytes) -> bytes:
        return pcm

    def end(self) -> bytes:
        return b""


@dataclass(frozen=True, slots=True, kw_only=True)
class Compression:
    threshold: float
    ratio: float
    attack: float
    release: float
    makeup: float

    @property
    def fingerprint(self) -> str:
        return f"{COMPRESSOR} {self.threshold} {self.ratio} {self.attack} {self.release} {self.makeup}"

    @property
    def arguments(self) -> str:
        return (
            f"threshold={_linear(self.threshold)}:ratio={self.ratio}:attack={self.attack}"
            f":release={self.release}:makeup={_linear(self.makeup)}"
        )


def _linear(decibels: float) -> float:
    return 10 ** (decibels / 20)


@dataclass(frozen=True, slots=True, kw_only=True)
class Filtering:
    graph: av.filter.Graph
    rate: int

    def push(self, pcm: bytes) -> bytes:
        step = self.rate // FRAMES_PER_SECOND * SAMPLE_BYTES
        for start in range(0, len(pcm), step):
            self.graph.push(_frame(pcm[start : start + step], self.rate))
        return b"".join(_pulled(self.graph))

    def end(self) -> bytes:
        self.graph.push(None)
        return b"".join(_pulled(self.graph))


def _tempo(factor: float) -> list[tuple[str, str]]:
    return [] if factor == NATURAL_PACE else [(METHOD, str(factor))]


def _compressing(compression: Compression | None) -> list[tuple[str, str]]:
    return [] if compression is None else [(COMPRESSOR, compression.arguments), *PCM_FORMAT]


def _filtered(rate: int, filters: list[tuple[str, str]]) -> Filtering | Unchanged:
    if not filters:
        return Unchanged()
    graph = av.filter.Graph()
    _ = graph.link_nodes(
        graph.add_abuffer(format="s16", sample_rate=rate, layout="mono"),
        *(graph.add(name, arguments) for name, arguments in filters),
        graph.add("abuffersink"),
    )
    graph.configure()
    return Filtering(graph=graph, rate=rate)


def pace(rate: int, factor: float) -> Filtering | Unchanged:
    return _filtered(rate, _tempo(factor))


def stretch(pcm: bytes, rate: int, factor: float) -> bytes:
    paced = pace(rate, factor)
    return paced.push(pcm) + paced.end()


@dataclass(frozen=True, slots=True, kw_only=True)
class FfmpegEffects:
    speed: float
    compression: Compression | None

    @property
    def fingerprint(self) -> str:
        compressing = "" if self.compression is None else f" {self.compression.fingerprint}"
        return f"{METHOD} {self.speed}{compressing}"

    def __call__(self, rate: int) -> Filtering | Unchanged:
        return _filtered(rate, [*_tempo(self.speed), *_compressing(self.compression)])
