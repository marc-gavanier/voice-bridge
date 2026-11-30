import logging
from dataclasses import dataclass, replace
from importlib.util import find_spec
from typing import TYPE_CHECKING, assert_never

from voice_bridge.configuration.settings import LiveKitInputProcessingSettings, NoInputProcessingSettings
from voice_bridge.features.hearing.abilities.listen.domain.reference import Alignment
from voice_bridge.features.hearing.abilities.listen.implementation.listen import ProcessedInput

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from voice_bridge.configuration.settings import InputProcessingSettings
    from voice_bridge.features.speaking.abilities.mix.domain.played import Played
    from voice_bridge.features.speaking.abilities.mix.domain.ports import Reference
    from voice_bridge.features.transport.abilities.carry.domain.received import Frame

logger = logging.getLogger(__name__)

type Heard = Callable[[Frame], Awaitable[None]]
type Finder = Callable[[str], object]


def alignment(settings: InputProcessingSettings, rate: int) -> Alignment:
    return Alignment(rate=rate, delay=settings.reference_delay, jitter=settings.jitter)


@dataclass(frozen=True, slots=True, kw_only=True)
class Unprocessed:
    def heard(self, frames: Heard) -> Heard:
        return frames

    def played(self, kept: Reference) -> Reference:
        return kept

    def retune(self, _settings: InputProcessingSettings, /) -> None:
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Processed:
    processing: ProcessedInput
    rate: int
    tune_stage: Callable[[InputProcessingSettings], None]

    def heard(self, frames: Heard) -> Heard:
        async def processed(frame: Frame) -> None:
            await frames(replace(frame, pcm=self.processing(frame)))

        return processed

    def played(self, kept: Reference) -> Reference:
        def both(played: Played, /) -> None:
            kept(played)
            self.processing.played(played)

        return both

    def retune(self, settings: InputProcessingSettings, /) -> None:
        self.processing.retune(alignment(settings, self.rate))
        self.tune_stage(settings)


def _livekit(settings: LiveKitInputProcessingSettings, rate: int, find: Finder) -> Processed | Unprocessed:
    if find("livekit") is None:
        logger.warning(
            "input_processing.adapter is livekit, but the livekit extra is not installed: nothing cancels the echo"
        )
        return Unprocessed()
    from voice_bridge.features.hearing.abilities.listen.implementation.livekit_echo_cancellation import (
        LiveKitEchoCancellation,
    )

    stage = LiveKitEchoCancellation(rate=rate, stream_delay=settings.livekit.stream_delay)

    def tune(tuned: InputProcessingSettings) -> None:
        match tuned:
            case LiveKitInputProcessingSettings(livekit=livekit):
                stage.stream_delay = livekit.stream_delay
            case NoInputProcessingSettings():
                pass
            case _:
                assert_never(tuned)

    logger.info(
        "echo cancelled by LiveKit, the reference %.0f ms late and the stream delay %.0f ms",
        settings.reference_delay * 1000,
        settings.livekit.stream_delay * 1000,
    )
    return Processed(
        processing=ProcessedInput(stage=stage, alignment=alignment(settings, rate)), rate=rate, tune_stage=tune
    )


def chosen_input(settings: InputProcessingSettings, rate: int, find: Finder = find_spec) -> Processed | Unprocessed:
    match settings:
        case NoInputProcessingSettings():
            return Unprocessed()
        case LiveKitInputProcessingSettings():
            return _livekit(settings, rate, find)
        case _:
            assert_never(settings)
