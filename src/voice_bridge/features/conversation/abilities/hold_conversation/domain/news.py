from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.conversation.domain.turn_taking import BridgeCut, NotificationMissed, NotificationSaid

if TYPE_CHECKING:
    from voice_bridge.features.conversation.domain.turn_taking import News


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsWording:
    cut_while_talking: str
    cut_while_silent: str
    notification_said: str
    notification_missed: str


def told(news: News, wording: NewsWording) -> str:
    match news:
        case BridgeCut(talking=True):
            return wording.cut_while_talking
        case BridgeCut():
            return wording.cut_while_silent
        case NotificationSaid(kind=kind):
            return wording.notification_said.format(kind=kind)
        case NotificationMissed(kind=kind):
            return wording.notification_missed.format(kind=kind)
        case _:
            assert_never(news)
