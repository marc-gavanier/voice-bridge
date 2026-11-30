from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterator

    from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable


class Decoder(Protocol):
    def __call__(self, location: str, rate: int, /) -> Iterator[bytes | AudioUnreadable]: ...


class AudioSource(Protocol):
    def find(self, asked: str, /) -> Audio | AudioRefused: ...
    def pick(self) -> Audio | AudioRefused: ...
