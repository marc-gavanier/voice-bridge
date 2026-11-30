import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, assert_never

import anyio

from voice_bridge.configuration.settings import ClaudeCodeAcknowledgementSettings, RouterAcknowledgementSettings
from voice_bridge.features.conversation.domain.turn_trace import AcknowledgementChosen
from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome, PhraseRules
from voice_bridge.features.speaking.abilities.acknowledge.implementation.acknowledge import Phrased
from voice_bridge.features.speaking.abilities.acknowledge.implementation.claude_code import (
    ClaudeCodeSetup,
    claude_code,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from anyio.abc import TaskGroup, TaskStatus

    from voice_bridge.configuration.language import PhrasingWording
    from voice_bridge.configuration.settings import AcknowledgementSettings, ClaudeCodePhrasingSettings
    from voice_bridge.features.conversation.domain.turn_trace import Report
    from voice_bridge.features.speaking.abilities.acknowledge.implementation.acknowledge import Clip, Clips, Voicing

logger = logging.getLogger(__name__)

GRACE: Final = 5.0


def claude_code_setup(settings: ClaudeCodePhrasingSettings, wording: PhrasingWording) -> ClaudeCodeSetup:
    return ClaudeCodeSetup(
        executable=settings.executable,
        model=settings.model,
        effort=settings.effort,
        prompt=wording.prompt,
        warm_up=wording.warm_up,
        turns=settings.turns,
        timeout=settings.timeout,
        retry=settings.retry,
        grace=GRACE,
    )


def chosen(outcome: PhraseOutcome, at: float) -> AcknowledgementChosen:
    return AcknowledgementChosen(
        words=outcome.words,
        sentence=outcome.sentence,
        source=outcome.source,
        reason=outcome.reason,
        phrasing=outcome.phrasing,
        voicing=outcome.voicing,
        waited=outcome.waited,
        at=at,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PhrasingWiring:
    voice: Voicing
    route_of: Callable[[str], str | None]
    telemetry: Callable[[Report], None]
    wording: PhrasingWording | None
    environment: Mapping[str, str]


@dataclass(slots=True, kw_only=True)
class Acknowledging:
    phrased: Phrased | None = None
    scope: anyio.CancelScope = field(default_factory=anyio.CancelScope)

    def anticipate(self, words: str) -> None:
        if self.phrased is not None:
            self.phrased.anticipate(words)


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchedAcknowledgement:
    acknowledging: Acknowledging
    clips: Clips

    async def __call__(self, words: str) -> Clip | None:
        phrased = self.acknowledging.phrased
        if phrased is None:
            return await self.clips(words)
        return await phrased.acknowledge(words, self.clips)


def _routed(wiring: PhrasingWiring, routes: tuple[str, ...]) -> Callable[[str], bool]:
    def routed(words: str) -> bool:
        return wiring.route_of(words) in routes

    return routed


def _told(wiring: PhrasingWiring) -> Callable[[PhraseOutcome], None]:
    def told(outcome: PhraseOutcome) -> None:
        wiring.telemetry(chosen(outcome, anyio.current_time()))

    return told


async def _phrase(
    settings: ClaudeCodeAcknowledgementSettings,
    wording: PhrasingWording,
    wiring: PhrasingWiring,
    acknowledging: Acknowledging,
    *,
    task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED,
) -> None:
    setup = claude_code_setup(settings.claude_code, wording)
    with acknowledging.scope:
        async with claude_code(setup, wiring.environment) as phrase, anyio.create_task_group() as tasks:
            phrased = Phrased(
                phrase=phrase,
                voice=wiring.voice,
                rules=PhraseRules(most_words=settings.most_words, forbidden=wording.forbidden),
                routed=_routed(wiring, settings.routed),
                wait=settings.wait,
                clock=anyio.current_time,
                tasks=tasks,
                told=_told(wiring),
            )
            acknowledging.phrased = phrased
            logger.info("%s through Claude Code writes the acknowledgements", setup.model)
            task_status.started()
            try:
                await anyio.sleep_forever()
            finally:
                phrased.closed = True


async def _start_phrasing(
    acknowledging: Acknowledging, settings: ClaudeCodeAcknowledgementSettings, wiring: PhrasingWiring, tasks: TaskGroup
) -> None:
    if wiring.wording is None:
        logger.warning("the language has no wording to write acknowledgements: the router says them")
        return
    await tasks.start(_phrase, settings, wiring.wording, wiring, acknowledging)


async def switch_acknowledgement(
    acknowledging: Acknowledging, settings: AcknowledgementSettings, wiring: PhrasingWiring, tasks: TaskGroup
) -> None:
    acknowledging.scope.cancel()
    acknowledging.phrased = None
    acknowledging.scope = anyio.CancelScope()
    match settings:
        case RouterAcknowledgementSettings():
            logger.info("the router says the acknowledgements")
        case ClaudeCodeAcknowledgementSettings():
            await _start_phrasing(acknowledging, settings, wiring, tasks)
        case _:
            assert_never(settings)
