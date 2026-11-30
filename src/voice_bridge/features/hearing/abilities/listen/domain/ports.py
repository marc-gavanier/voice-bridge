from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import Estimate


class Judge(Protocol):
    def __call__(self, audio: bytes, /) -> float: ...


class VoiceDetector(Protocol):
    def __call__(self, pcm: bytes, /) -> float: ...


class Sound(Protocol):
    @property
    def pcm(self) -> bytes: ...
    @property
    def at(self) -> float: ...


class InputStage(Protocol):
    def __call__(self, heard: bytes, reference: bytes, /) -> bytes: ...


class DelayEstimator(Protocol):
    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None: ...
