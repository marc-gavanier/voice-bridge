import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from voice_bridge.features.speaking.abilities.mix.domain.mixing import (
    BUSES,
    Flow,
    Layer,
    Mix,
    ahead,
    empty_mix,
    hear,
    left,
    pull,
    queue,
    retuned,
    stop,
    turn_paused,
)
from voice_bridge.features.speaking.abilities.mix.domain.played import Pause, Played

if TYPE_CHECKING:
    from collections.abc import Callable

    from voice_bridge.features.speaking.abilities.mix.domain.ducking import DuckingRules
    from voice_bridge.features.speaking.abilities.mix.domain.ports import Pauses, Reference

logger = logging.getLogger(__name__)


def _unheard(_played: Played, /) -> None:
    return None


def _untold(_pause: Pause, /) -> None:
    return None


@dataclass(slots=True, kw_only=True)
class Player:
    clock: Callable[[], float]
    reference: Reference = field(default=_unheard)
    pauses: Pauses = field(default=_untold)
    mix: Mix = field(default_factory=lambda: empty_mix(ducking=None, held=None))
    paused: bool = False

    def play(self, layer: Layer, pcm: bytes) -> None:
        if BUSES[layer].flow is Flow.IN_TURN and not ahead(self.mix):
            logger.info("playback starts")
        self.mix = queue(self.mix, layer, pcm)

    def stop(self, layer: Layer) -> None:
        self.mix = stop(self.mix, layer)

    def queued(self, layer: Layer) -> int:
        return left(self.mix, layer)

    def hear(self, *, talking: bool) -> None:
        self.mix = hear(self.mix, talking=talking)

    def retune(self, *, ducking: DuckingRules, held: int) -> None:
        self.mix = retuned(self.mix, ducking=ducking, held=held)

    def __call__(self, size: int, /) -> bytes:
        pcm, self.mix = pull(self.mix, size)
        if pcm:
            self.reference(Played(pcm=pcm, at=self.clock()))
        self._tell_pause()
        return pcm

    def _tell_pause(self) -> None:
        paused = turn_paused(self.mix)
        if paused != self.paused:
            self.paused = paused
            logger.info("playback %s", "paused" if paused else "resumed")
            self.pauses(Pause(paused=paused, at=self.clock()))

    def channel(self, layer: Layer) -> Channel:
        return Channel(player=self, layer=layer)


@dataclass(frozen=True, slots=True, kw_only=True)
class Channel:
    player: Player
    layer: Layer

    def play(self, pcm: bytes) -> None:
        self.player.play(self.layer, pcm)

    def stop(self) -> None:
        self.player.stop(self.layer)

    def queued(self) -> int:
        return self.player.queued(self.layer)
