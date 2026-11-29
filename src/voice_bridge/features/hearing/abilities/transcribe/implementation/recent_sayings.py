from dataclasses import dataclass
from typing import TYPE_CHECKING

from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules, Saying, is_echo, remember

if TYPE_CHECKING:
    from collections.abc import Callable

    from voice_bridge.features.hearing.abilities.transcribe.domain.ports import Likeness


@dataclass(slots=True, kw_only=True)
class RecentSayings:
    likeness: Likeness
    rules: EchoRules
    clock: Callable[[], float]
    recent: tuple[Saying, ...] = ()

    def said(self, sentence: str, at: float, /) -> None:
        self.recent = remember(self.recent, Saying(sentence=sentence, at=at), self.rules)

    def __call__(self, text: str, /) -> bool:
        return is_echo(text, self.recent, self.clock(), self.rules, self.likeness)
