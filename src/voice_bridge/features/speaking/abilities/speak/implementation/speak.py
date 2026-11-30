import logging
from typing import TYPE_CHECKING

from voice_bridge.features.speaking.abilities.speak.domain.ports import SynthesisFailed
from voice_bridge.features.speaking.domain.text import for_the_ear, split_sentences

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from voice_bridge.features.speaking.abilities.speak.domain.ports import Synthesis

logger = logging.getLogger(__name__)


def sentences_of(text: str) -> tuple[str, ...]:
    return split_sentences(for_the_ear(text))


def _no_voice(failed: SynthesisFailed) -> None:
    logger.warning("no voice for %r: %s", failed.sentence, failed.reason)


async def voice_of(synthesis: Synthesis, sentence: str) -> bytes | None:
    match await synthesis.whole(sentence):
        case SynthesisFailed() as failed:
            _no_voice(failed)
            return None
        case pcm:
            return pcm


async def voice_streamed(synthesis: Synthesis, sentence: str, hear: Callable[[bytes], Awaitable[None]]) -> bool:
    failed = await synthesis.stream(sentence, hear)
    if failed is not None:
        _no_voice(failed)
        return False
    return True
