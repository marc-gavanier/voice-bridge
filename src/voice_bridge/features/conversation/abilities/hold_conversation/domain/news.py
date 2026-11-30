from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.conversation.domain.turn_taking import BridgeCut

if TYPE_CHECKING:
    from voice_bridge.features.conversation.domain.turn_taking import News


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsWording:
    cut_while_talking: str
    cut_while_silent: str


def told(news: News, wording: NewsWording) -> str:
    match news:
        case BridgeCut(talking=True):
            return wording.cut_while_talking
        case BridgeCut():
            return wording.cut_while_silent
        case _:
            assert_never(news)
