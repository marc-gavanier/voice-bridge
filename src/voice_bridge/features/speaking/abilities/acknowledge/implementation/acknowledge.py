import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.speaking.abilities.acknowledge.domain.candidates import candidates
from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome, PhraseRefused, checked

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from anyio.abc import TaskGroup

    from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseRules
    from voice_bridge.features.speaking.abilities.acknowledge.domain.ports import Draw, Phrasing

logger = logging.getLogger(__name__)

PHRASED: Final = "phrased"
ROUTED: Final = "routed"

type Clip = tuple[str, bytes]
type Voicing = Callable[[str], Awaitable[bytes | None]]


def _no_kind(_words: str) -> int | None:
    return None


@dataclass(slots=True, kw_only=True)
class Clips:
    draw: Draw
    kind: Callable[[str], int | None] = field(default=_no_kind)
    pools: list[dict[str, bytes]] = field(default_factory=list)
    last: str | None = None

    async def __call__(self, words: str) -> Clip | None:
        found = candidates(self.pools, self.kind(words), self.last)
        if found is None:
            return None
        sentence = self.draw(found.sentences)
        self.last = sentence
        return sentence, self.pools[found.pool][sentence]


async def _voiced(voice: Voicing, sentences: Sequence[str]) -> dict[str, bytes]:
    clips: dict[str, bytes] = {}
    for sentence in sentences:
        pcm = await voice(sentence)
        if pcm is not None:
            clips[sentence] = pcm
    return clips


async def record_acknowledgements(clips: Clips, voice: Voicing, pools: Sequence[Sequence[str]]) -> None:
    recorded = [await _voiced(voice, sentences) for sentences in pools]
    clips.pools = recorded
    logger.info("%d acknowledgements ready", sum(len(pool) for pool in recorded))


@dataclass(slots=True)
class _Speculation:
    done: anyio.Event
    clip: Clip | None = None
    reason: str | None = None
    phrasing: float | None = None
    voicing: float | None = None


@dataclass(slots=True, kw_only=True)
class Phrased:
    phrase: Phrasing
    voice: Voicing
    rules: PhraseRules
    routed: Callable[[str], bool]
    wait: float
    clock: Callable[[], float]
    tasks: TaskGroup
    told: Callable[[PhraseOutcome], None]
    speculations: dict[str, _Speculation] = field(default_factory=dict)
    last: str | None = None
    closed: bool = False

    def _skipped(self, words: str) -> str | None:
        if self.closed:
            return "closed"
        if self.routed(words):
            return "kept by the router"
        return None

    def anticipate(self, words: str) -> None:
        if words in self.speculations or self._skipped(words) is not None:
            return
        speculation = _Speculation(done=anyio.Event())
        self.speculations[words] = speculation
        _ = self.tasks.start_soon(self._written, words, speculation)

    async def _voiced(self, sentence: str, speculation: _Speculation) -> None:
        started = self.clock()
        pcm = await self.voice(sentence)
        speculation.voicing = self.clock() - started
        if pcm is None:
            speculation.reason = "unvoiced"
            return
        speculation.clip = (sentence, pcm)

    async def _written(self, words: str, speculation: _Speculation) -> None:
        started = self.clock()
        try:
            text = await self.phrase(words)
            speculation.phrasing = self.clock() - started
            match None if text is None else checked(text, self.rules, last=self.last):
                case None:
                    speculation.reason = "no phrase"
                case PhraseRefused(reason=reason, phrase=phrase, matched=matched):
                    logger.info("phrase refused as %s (%s): %r", reason, matched, phrase)
                    speculation.reason = reason
                case sentence:
                    await self._voiced(sentence, speculation)
        finally:
            speculation.done.set()

    def _taken(self, words: str) -> _Speculation:
        self.anticipate(words)
        speculation = self.speculations[words]
        self.speculations.clear()
        return speculation

    async def _routed(
        self, words: str, clips: Clips, reason: str, speculation: _Speculation | None, waited: float
    ) -> Clip | None:
        clip = await clips(words)
        self.told(
            PhraseOutcome(
                words=words,
                sentence=None if clip is None else clip[0],
                source=ROUTED,
                reason=reason,
                phrasing=None if speculation is None else speculation.phrasing,
                voicing=None if speculation is None else speculation.voicing,
                waited=waited,
            )
        )
        return clip

    async def acknowledge(self, words: str, clips: Clips) -> Clip | None:
        started = self.clock()
        skipped = self._skipped(words)
        if skipped is not None:
            self.speculations.clear()
            return await self._routed(words, clips, skipped, None, 0.0)
        speculation = self._taken(words)
        with anyio.move_on_after(self.wait):
            await speculation.done.wait()
        waited = self.clock() - started
        if speculation.clip is None:
            return await self._routed(words, clips, speculation.reason or "late", speculation, waited)
        sentence = speculation.clip[0]
        self.last = sentence
        clips.last = sentence
        logger.info("acknowledgement phrased in %.2f s, voiced in %.2f s", speculation.phrasing, speculation.voicing)
        self.told(
            PhraseOutcome(
                words=words,
                sentence=sentence,
                source=PHRASED,
                reason=None,
                phrasing=speculation.phrasing,
                voicing=speculation.voicing,
                waited=waited,
            )
        )
        return speculation.clip
