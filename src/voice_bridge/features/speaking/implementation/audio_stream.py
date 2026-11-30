from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused

if TYPE_CHECKING:
    from voice_bridge.features.speaking.domain.ports import Decoder


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioStream:
    url: str
    decode: Decoder
    rate: int

    def _name(self) -> str:
        parts = urlsplit(self.url)
        return f"{parts.hostname}{parts.path}"

    def find(self, asked: str, /) -> Audio | AudioRefused:
        return AudioRefused(reason=f"{self._name()} is a stream and plays no file: {asked}")

    def pick(self) -> Audio:
        return Audio(name=self._name(), frames=self.decode(self.url, self.rate), live=True)
