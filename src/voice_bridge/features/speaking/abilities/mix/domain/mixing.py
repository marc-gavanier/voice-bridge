from array import array
from dataclasses import dataclass, replace
from enum import Enum, auto
from itertools import zip_longest
from typing import TYPE_CHECKING, Final

from voice_bridge.features.speaking.abilities.mix.domain.ducking import FULL, Ducking, DuckingRules, duck, unducked
from voice_bridge.features.speaking.abilities.mix.domain.ducking import heard as ducking_heard

if TYPE_CHECKING:
    from collections.abc import Mapping

PEAK: Final = 32767
TROUGH: Final = -32768
SAMPLE: Final = 2


class Layer(Enum):
    VOICE = auto()
    CLIP = auto()
    TOOLS = auto()
    MUSIC = auto()


class Flow(Enum):
    IN_TURN = auto()
    AT_ONCE = auto()
    LIVE = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class Bus:
    priority: int
    flow: Flow


BUSES: Final[Mapping[Layer, Bus]] = {
    Layer.VOICE: Bus(priority=4, flow=Flow.IN_TURN),
    Layer.CLIP: Bus(priority=3, flow=Flow.IN_TURN),
    Layer.TOOLS: Bus(priority=2, flow=Flow.LIVE),
    Layer.MUSIC: Bus(priority=1, flow=Flow.AT_ONCE),
}
TOP: Final = max(bus.priority for bus in BUSES.values())
PAUSED: Final = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Sound:
    pcm: bytes
    position: int
    start: int

    @property
    def left(self) -> int:
        return len(self.pcm) - self.position

    @property
    def end(self) -> int:
        return self.start + self.left if self.left else 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Mix:
    layers: Mapping[Layer, Sound]
    levels: Mapping[Layer, Ducking]
    held: int | None


NO_SOUND: Final = Sound(pcm=b"", position=0, start=0)


def _flows(layer: Layer, flow: Flow) -> bool:
    return BUSES[layer].flow is flow


def _rules_of(layer: Layer, rules: DuckingRules) -> DuckingRules:
    if _flows(layer, Flow.IN_TURN):
        return replace(rules, lowered=PAUSED)
    return rules


def _levels(rules: DuckingRules | None) -> Mapping[Layer, Ducking]:
    if rules is None:
        return {}
    return {layer: unducked(_rules_of(layer, rules)) for layer, bus in BUSES.items() if bus.priority < TOP}


def empty_mix(*, ducking: DuckingRules | None, held: int | None) -> Mix:
    return Mix(layers={}, levels=_levels(ducking), held=held)


def queued(mix: Mix) -> int:
    return max((sound.end for sound in mix.layers.values()), default=0)


def left(mix: Mix, layer: Layer) -> int:
    return mix.layers.get(layer, NO_SOUND).left


def ahead(mix: Mix) -> int:
    return max((sound.end for layer, sound in mix.layers.items() if _flows(layer, Flow.IN_TURN)), default=0)


def _latest(pcm: bytes, held: int | None) -> bytes:
    if held is None:
        return pcm
    kept = held - held % SAMPLE
    return pcm[len(pcm) - min(len(pcm), kept) :]


def _following(mix: Mix, layer: Layer, sound: Sound, pcm: bytes) -> Sound:
    if _flows(layer, Flow.LIVE):
        return Sound(pcm=_latest(sound.pcm[sound.position :] + pcm, mix.held), position=0, start=0)
    if sound.left:
        return replace(sound, pcm=sound.pcm[sound.position :] + pcm, position=0)
    return Sound(pcm=pcm, position=0, start=ahead(mix) if _flows(layer, Flow.IN_TURN) else 0)


def queue(mix: Mix, layer: Layer, pcm: bytes) -> Mix:
    following = _following(mix, layer, mix.layers.get(layer, NO_SOUND), pcm)
    return replace(mix, layers={**mix.layers, layer: following})


def _dropped(stopped: Layer, layer: Layer) -> bool:
    return layer is stopped or (_flows(stopped, Flow.IN_TURN) and _flows(layer, Flow.IN_TURN))


def stop(mix: Mix, layer: Layer) -> Mix:
    return replace(mix, layers={each: sound for each, sound in mix.layers.items() if not _dropped(layer, each)})


def hear(mix: Mix, *, talking: bool) -> Mix:
    return replace(
        mix, levels={layer: ducking_heard(ducking, talking=talking) for layer, ducking in mix.levels.items()}
    )


def _waits(layer: Layer, sound: Sound, size: int) -> bool:
    return _flows(layer, Flow.LIVE) and sound.left < size


def _window(sound: Sound, size: int) -> array[int]:
    lead = min(sound.start, size)
    return array("h", bytes(lead) + sound.pcm[sound.position : sound.position + size - lead])


def _after(sound: Sound, size: int) -> Sound:
    lead = min(sound.start, size)
    return replace(sound, position=min(len(sound.pcm), sound.position + size - lead), start=sound.start - lead)


def _ramped(window: array[int], start: float, end: float) -> array[int]:
    if start == end == FULL:
        return window
    count = len(window)
    return array("h", (round(sample * (start + (end - start) * index / count)) for index, sample in enumerate(window)))


def _clipped(*column: int) -> int:
    return max(TROUGH, min(PEAK, sum(column)))


def _summed(windows: list[array[int]]) -> bytes:
    return array("h", (_clipped(*column) for column in zip_longest(*windows, fillvalue=0))).tobytes()


def _sounding(sounds: Mapping[Layer, Sound], size: int) -> tuple[int, ...]:
    return tuple(BUSES[layer].priority for layer, sound in sounds.items() if sound.left and sound.start < size)


def _moved(mix: Mix, sounding: tuple[int, ...], size: int) -> Mapping[Layer, Ducking]:
    return {
        layer: duck(
            ducking, voice=any(priority > BUSES[layer].priority for priority in sounding), samples=size // SAMPLE
        )
        for layer, ducking in mix.levels.items()
    }


def _level(levels: Mapping[Layer, Ducking], layer: Layer) -> float:
    ducking = levels.get(layer)
    return FULL if ducking is None else ducking.level


def _silenced(layer: Layer, before: Mapping[Layer, Ducking], after: Mapping[Layer, Ducking]) -> bool:
    return not _flows(layer, Flow.LIVE) and not _level(before, layer) and not _level(after, layer)


def _held_back(sounds: Mapping[Layer, Sound], paused: set[Layer]) -> set[Layer]:
    if any(_flows(layer, Flow.IN_TURN) for layer in paused):
        return paused | {layer for layer in sounds if _flows(layer, Flow.IN_TURN)}
    return paused


def pull(mix: Mix, size: int) -> tuple[bytes, Mix]:
    playing = {layer: sound for layer, sound in mix.layers.items() if not _waits(layer, sound, size)}
    levels = _moved(mix, _sounding(playing, size), size)
    moved = replace(mix, levels=levels)
    if queued(mix) < size:
        return b"", moved
    paused = _held_back(playing, {layer for layer in playing if _silenced(layer, mix.levels, levels)})
    heard = {layer: sound for layer, sound in playing.items() if layer not in paused}
    if not heard:
        return b"", moved
    windows = [
        _ramped(_window(sound, size), _level(mix.levels, layer), _level(levels, layer))
        for layer, sound in heard.items()
    ]
    return _summed(windows), replace(
        moved, layers={**mix.layers, **{layer: _after(sound, size) for layer, sound in heard.items()}}
    )


def retuned(mix: Mix, *, ducking: DuckingRules, held: int) -> Mix:
    return replace(
        mix,
        levels={layer: replace(each, rules=_rules_of(layer, ducking)) for layer, each in mix.levels.items()},
        held=held,
    )


def turn_paused(mix: Mix) -> bool:
    return any(
        _flows(layer, Flow.IN_TURN) and sound.left and not _level(mix.levels, layer)
        for layer, sound in mix.layers.items()
    )
