import logging
from dataclasses import dataclass, replace
from importlib.util import find_spec
from typing import TYPE_CHECKING, assert_never

from voice_bridge.configuration.settings import LiveKitInputProcessingSettings, NoInputProcessingSettings
from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import Following, started
from voice_bridge.features.hearing.abilities.listen.domain.reference import Alignment
from voice_bridge.features.hearing.abilities.listen.implementation.listen import DelayFollower, ProcessedInput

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
    history = settings.follow.window + settings.follow.longest if settings.follow.adapter != "none" else 0.0
    return Alignment(rate=rate, delay=settings.reference_delay, jitter=settings.jitter, history=history)


def following(settings: InputProcessingSettings) -> Following:
    return Following(
        strength=settings.follow.strength, agreement=settings.follow.agreement, longest=settings.follow.longest
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Unprocessed:
    def heard(self, frames: Heard) -> Heard:
        return frames

    def played(self, kept: Reference) -> Reference:
        return kept

    def retune(self, _settings: InputProcessingSettings, /) -> None:
        return None

    async def follow(self) -> None:
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Processed:
    processing: ProcessedInput
    rate: int
    tune_stage: Callable[[InputProcessingSettings], None]
    lead: Callable[[InputProcessingSettings], float]
    follower: DelayFollower | None
    every: float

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
        if self.follower is not None:
            self.follower.retune(
                rules=following(settings),
                window=settings.follow.window,
                lead=self.lead(settings),
                alignment=alignment(settings, self.rate),
            )

    async def follow(self) -> None:
        if self.follower is not None:
            await self.follower.follow(self.every)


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

    def lead(tuned: InputProcessingSettings) -> float:
        match tuned:
            case LiveKitInputProcessingSettings(livekit=livekit):
                return livekit.stream_delay
            case NoInputProcessingSettings():
                return stage.stream_delay
            case _:
                assert_never(tuned)

    logger.info(
        "echo cancelled by LiveKit, the reference %.0f ms late and the stream delay %.0f ms",
        settings.reference_delay * 1000,
        settings.livekit.stream_delay * 1000,
    )
    processing = ProcessedInput(stage=stage, alignment=alignment(settings, rate))
    return Processed(
        processing=processing,
        rate=rate,
        tune_stage=tune,
        lead=lead,
        follower=_follower(settings, processing, find),
        every=settings.follow.every,
    )


def _follower(
    settings: LiveKitInputProcessingSettings, processing: ProcessedInput, find: Finder
) -> DelayFollower | None:
    if settings.follow.adapter == "none":
        return None
    if find("pyroomacoustics") is None:
        logger.warning(
            "input_processing.follow.adapter is pyroomacoustics, but it is not installed: the echo's delay stays fixed"
        )
        return None
    from voice_bridge.features.hearing.abilities.listen.implementation.pyroomacoustics_delay import (
        PyroomacousticsDelay,
    )

    logger.info(
        "the delay of the echo is followed from %.0f ms",
        (settings.reference_delay + settings.livekit.stream_delay) * 1000,
    )
    return DelayFollower(
        processing=processing,
        estimator=PyroomacousticsDelay(rate=processing.alignment.rate),
        rules=following(settings),
        window=settings.follow.window,
        lead=settings.livekit.stream_delay,
        state=started(settings.reference_delay + settings.livekit.stream_delay),
    )


def chosen_input(settings: InputProcessingSettings, rate: int, find: Finder = find_spec) -> Processed | Unprocessed:
    match settings:
        case NoInputProcessingSettings():
            return Unprocessed()
        case LiveKitInputProcessingSettings():
            return _livekit(settings, rate, find)
        case _:
            assert_never(settings)
