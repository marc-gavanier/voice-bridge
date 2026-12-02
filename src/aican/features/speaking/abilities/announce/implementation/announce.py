import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican.features.speaking.abilities.announce.domain.wording import Wording, every_sentence, sentence_for

if TYPE_CHECKING:
    from aican.features.speaking.abilities.announce.domain.ports import Voice

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class Announcements:
    wording: Wording
    clips: dict[str, bytes] = field(default_factory=dict)

    def __call__(self, at_work: int) -> tuple[str, bytes] | None:
        sentence = sentence_for(self.wording, at_work)
        if sentence is None:
            return None
        return self._clip(sentence)

    def voice_lost(self) -> tuple[str, bytes] | None:
        return self._clip(self.wording.voice_lost)

    def voice_starting(self) -> tuple[str, bytes] | None:
        return self._clip(self.wording.voice_starting)

    def _clip(self, sentence: str) -> tuple[str, bytes] | None:
        pcm = self.clips.get(sentence)
        return None if pcm is None else (sentence, pcm)


async def record_announcements(announcements: Announcements, voice: Voice) -> None:
    clips: dict[str, bytes] = {}
    for sentence in every_sentence(announcements.wording):
        pcm = await voice(sentence)
        if pcm is not None:
            clips[sentence] = pcm
    announcements.clips = clips
    logger.info("%d announcements ready", len(clips))
