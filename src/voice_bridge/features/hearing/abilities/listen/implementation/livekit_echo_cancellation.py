from dataclasses import dataclass, field
from typing import Final

from livekit import rtc

from voice_bridge.libraries.audio.pcm import SAMPLE_BYTES

BLOCK: Final = 0.01


def _echo_canceller() -> rtc.AudioProcessingModule:
    return rtc.AudioProcessingModule(echo_cancellation=True)


@dataclass(slots=True, kw_only=True)
class LiveKitEchoCancellation:
    rate: int
    stream_delay: float
    module: rtc.AudioProcessingModule = field(default_factory=_echo_canceller)

    @property
    def _samples(self) -> int:
        return round(self.rate * BLOCK)

    def _frame(self, pcm: bytes) -> rtc.AudioFrame:
        return rtc.AudioFrame(pcm.ljust(self._samples * SAMPLE_BYTES, b"\x00"), self.rate, 1, self._samples)

    def _block(self, heard: bytes, reference: bytes) -> bytes:
        self.module.process_reverse_stream(self._frame(reference))
        self.module.set_stream_delay_ms(round(self.stream_delay * 1000))
        frame = self._frame(heard)
        self.module.process_stream(frame)
        return frame.data.tobytes()[: len(heard)]

    def __call__(self, heard: bytes, reference: bytes, /) -> bytes:
        size = self._samples * SAMPLE_BYTES
        return b"".join(
            self._block(heard[start : start + size], reference[start : start + size])
            for start in range(0, len(heard), size)
        )
