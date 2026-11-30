import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from voice_bridge.features.understanding.domain.meaning import Meaning, Route, meaning_of

if TYPE_CHECKING:
    from voice_bridge.features.understanding.abilities.understand.domain.ports import Flag, Scores

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class Understanding:
    scores: Scores
    routes: tuple[Route, ...]
    last: tuple[str, Meaning] | None = None

    def __call__(self, words: str) -> Meaning:
        if self.last is not None and self.last[0] == words:
            return self.last[1]
        meaning = meaning_of(self.scores(words.strip()), self.routes)
        name = "nothing" if meaning.route is None else self.routes[meaning.route].name
        logger.info("understood %r as %s (%.2f)", words, name, meaning.score)
        self.last = (words, meaning)
        return meaning

    def reroute(self, routes: tuple[Route, ...]) -> None:
        self.routes = routes
        self.last = None


def follow(flag: Flag, meaning: Meaning) -> None:
    if meaning.stops:
        flag.hoist()
        logger.info("stop asked: tools refused until the next message")
    elif flag.lower():
        logger.info("stop lifted by a new message")
