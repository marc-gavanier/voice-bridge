from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol

import anyio
import faster_whisper

from voice_bridge.features.hearing.abilities.transcribe.domain.transcript import Transcript
from voice_bridge.libraries.audio.pcm import resample, to_float

if TYPE_CHECKING:
    from collections.abc import Iterable

    import numpy as np
    import numpy.typing as npt

WHISPER_RATE: Final = 16000


class Segment(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def no_speech_prob(self) -> float: ...
    @property
    def avg_logprob(self) -> float: ...


class WhisperModel(Protocol):
    def transcribe(
        self,
        audio: npt.NDArray[np.float32],
        *,
        language: str | None = None,
        beam_size: int = 5,
        vad_filter: bool = False,
        condition_on_previous_text: bool = True,
    ) -> tuple[Iterable[Segment], object]: ...


def _describe(segment: Segment) -> str:
    return f"« {segment.text.strip()} » no speech {segment.no_speech_prob:.2f}, confidence {segment.avg_logprob:.2f}"


def _transcribe(model: WhisperModel, pcm: bytes, rate: int, language: str) -> Transcript:
    samples = to_float(resample(pcm, from_rate=rate, to_rate=WHISPER_RATE))
    segments, _ = model.transcribe(
        samples, language=language, beam_size=1, vad_filter=True, condition_on_previous_text=False
    )
    heard = tuple(segments)
    return Transcript(
        text=" ".join(segment.text.strip() for segment in heard).strip(),
        scores=" | ".join(map(_describe, heard)) or "no segment",
    )


@dataclass(frozen=True, slots=True)
class FasterWhisper:
    model: WhisperModel

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return await anyio.to_thread.run_sync(partial(_transcribe, self.model, pcm, rate, language))


async def load_whisper(model: str, *, revision: str | None, device: str, compute_type: str) -> FasterWhisper:
    loaded = await anyio.to_thread.run_sync(
        partial(faster_whisper.WhisperModel, model, revision=revision, device=device, compute_type=compute_type)
    )
    return FasterWhisper(loaded)
