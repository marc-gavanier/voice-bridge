import logging
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import anyio

from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import (
    Followed,
    Following,
    followed,
    reference_delay,
)
from voice_bridge.features.hearing.abilities.listen.domain.heard import Heard, Turn, heard_frame, paused
from voice_bridge.features.hearing.abilities.listen.domain.reference import (
    NOTHING_PLAYED,
    Alignment,
    Timeline,
    heard,
    played,
    recent,
)
from voice_bridge.features.hearing.abilities.listen.domain.voicing import Voicing, is_voiced
from voice_bridge.features.hearing.domain.utterance import NOTHING_HEARD, Frame, Listening, UtteranceRules
from voice_bridge.libraries.audio.pcm import duration, level

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable

    from anyio.streams.memory import MemoryObjectReceiveStream

    from voice_bridge.features.hearing.abilities.listen.domain.ports import (
        DelayEstimator,
        InputStage,
        Sound,
        VoiceDetector,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Ears:
    detector: VoiceDetector
    voicing: Voicing
    rules: UtteranceRules
    rate: int
    turn: Turn | None = None


@dataclass(slots=True, kw_only=True)
class ProcessedInput:
    stage: InputStage
    alignment: Alignment
    timeline: Timeline = field(default=NOTHING_PLAYED)

    def played(self, sound: Sound, /) -> None:
        self.timeline = played(self.timeline, sound.pcm, sound.at, self.alignment)

    def __call__(self, sound: Sound, /) -> bytes:
        self.timeline, reference = heard(self.timeline, sound.pcm, sound.at, self.alignment)
        return self.stage(sound.pcm, reference)

    def retune(self, alignment: Alignment) -> None:
        self.alignment = alignment


@dataclass(slots=True, kw_only=True)
class DelayFollower:
    processing: ProcessedInput
    estimator: DelayEstimator
    rules: Following
    window: float
    lead: float
    state: Followed

    def _align(self) -> None:
        self.processing.retune(replace(self.processing.alignment, delay=reference_delay(self.state.echo, self.lead)))

    async def estimate(self) -> None:
        taken = recent(
            self.processing.timeline, self.window, self.window + self.rules.longest, self.processing.alignment.rate
        )
        if taken is None:
            return
        estimate = await anyio.to_thread.run_sync(self.estimator, taken.heard, taken.played)
        echo = self.state.echo
        self.state = followed(self.state, estimate, self.rules)
        if self.state.echo != echo:
            logger.info("the echo now comes %.0f ms after it was played", self.state.echo * 1000)
        self._align()

    async def follow(self, every: float) -> None:
        while True:
            await anyio.sleep(every)
            await self.estimate()

    def retune(self, *, rules: Following, window: float, lead: float, alignment: Alignment) -> None:
        self.rules = rules
        self.window = window
        self.lead = lead
        self.processing.retune(alignment)
        self._align()


@dataclass(frozen=True, slots=True, kw_only=True)
class Tuning:
    voicing: Voicing
    rules: UtteranceRules
    turn_threshold: float | None


def _turn(turn: Turn | None, threshold: float | None) -> Turn | None:
    if turn is None or threshold is None:
        return turn
    return replace(turn, threshold=threshold)


def tuned(ears: Ears, tuning: Tuning) -> Ears:
    return replace(ears, voicing=tuning.voicing, rules=tuning.rules, turn=_turn(ears.turn, tuning.turn_threshold))


def _latest(ears: Ears, tunings: MemoryObjectReceiveStream[Tuning]) -> Ears:
    try:
        tuning = tunings.receive_nowait()
    except anyio.WouldBlock, anyio.EndOfStream:
        return ears
    return _latest(tuned(ears, tuning), tunings)


def _frame(ears: Ears, sound: Sound) -> Frame:
    return Frame(
        pcm=sound.pcm,
        voiced=is_voiced(ears.voicing, probability=ears.detector(sound.pcm), volume=level(sound.pcm)),
        at=sound.at,
        duration=duration(sound.pcm, ears.rate),
    )


def advance(ears: Ears, state: Listening, tick: Sound | None, now: float) -> tuple[Listening, tuple[Heard, ...]]:
    if tick is None:
        return paused(state, now, ears.rules, ears.turn)
    return heard_frame(state, _frame(ears, tick), ears.rules, ears.turn)


async def listen(
    ears: Ears,
    ticks: AsyncIterable[Sound | None],
    report: Callable[[Heard], Awaitable[None]],
    clock: Callable[[], float],
    tunings: MemoryObjectReceiveStream[Tuning],
) -> None:
    state = NOTHING_HEARD
    current = ears
    async for tick in ticks:
        current = _latest(current, tunings)
        state, heard = advance(current, state, tick, clock())
        for each in heard:
            await report(each)
