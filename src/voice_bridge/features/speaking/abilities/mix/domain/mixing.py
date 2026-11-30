from array import array
from dataclasses import dataclass, replace
from enum import Enum, auto
from itertools import zip_longest
from typing import TYPE_CHECKING, Final

from voice_bridge.features.speaking.abilities.mix.domain.ducking import FULL, Ducking, DuckingRules, duck
from voice_bridge.features.speaking.abilities.mix.domain.ducking import heard as ducking_heard

if TYPE_CHECKING:
    from collections.abc import Mapping

PEAK: Final = 32767
TROUGH: Final = -32768
SAMPLE: Final = 2


class Layer(Enum):
    VOICE = auto()
    MUSIC = auto()
    TOOLS = auto()


LIVE: Final = frozenset({Layer.TOOLS})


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
    ducking: Ducking | None
    held: int | None


NO_SOUND: Final = Sound(pcm=b"", position=0, start=0)


def empty_mix(*, ducking: Ducking | None, held: int | None) -> Mix:
    return Mix(layers={}, ducking=ducking, held=held)


def queued(mix: Mix) -> int:
    return max((sound.end for sound in mix.layers.values()), default=0)


def ahead(mix: Mix) -> int:
    return max((sound.end for layer, sound in mix.layers.items() if layer not in LIVE), default=0)


def _latest(pcm: bytes, held: int | None) -> bytes:
    if held is None:
        return pcm
    kept = held - held % SAMPLE
    return pcm[len(pcm) - min(len(pcm), kept) :]


def _following(mix: Mix, layer: Layer, sound: Sound, pcm: bytes) -> Sound:
    if layer in LIVE:
        return Sound(pcm=_latest(sound.pcm[sound.position :] + pcm, mix.held), position=0, start=0)
    if sound.left:
        return replace(sound, pcm=sound.pcm[sound.position :] + pcm, position=0)
    return Sound(pcm=pcm, position=0, start=ahead(mix))


def queue(mix: Mix, layer: Layer, pcm: bytes) -> Mix:
    following = _following(mix, layer, mix.layers.get(layer, NO_SOUND), pcm)
    return replace(mix, layers={**mix.layers, layer: following})


def stop(mix: Mix) -> Mix:
    return replace(mix, layers={layer: sound for layer, sound in mix.layers.items() if layer in LIVE})


def hear(mix: Mix, *, talking: bool) -> Mix:
    if mix.ducking is None:
        return mix
    return replace(mix, ducking=ducking_heard(mix.ducking, talking=talking))


def _waits(layer: Layer, sound: Sound, size: int) -> bool:
    return layer in LIVE and sound.left < size


def _window(sound: Sound, size: int) -> array[int]:
    lead = min(sound.start, size)
    return array("h", bytes(lead) + sound.pcm[sound.position : sound.position + size - lead])


def _after(sound: Sound, size: int) -> Sound:
    lead = min(sound.start, size)
    return replace(sound, position=min(len(sound.pcm), sound.position + size - lead), start=sound.start - lead)


def _ramped(window: array[int], start: float, end: float) -> array[int]:
    count = len(window)
    return array("h", (round(sample * (start + (end - start) * index / count)) for index, sample in enumerate(window)))


def _clipped(*column: int) -> int:
    return max(TROUGH, min(PEAK, sum(column)))


def _summed(windows: list[array[int]]) -> bytes:
    return array("h", (_clipped(*column) for column in zip_longest(*windows, fillvalue=0))).tobytes()


def _voiced(mix: Mix, size: int) -> bool:
    voice = mix.layers.get(Layer.VOICE, NO_SOUND)
    return bool(voice.left) and voice.start < size


def _ducked(mix: Mix, size: int) -> tuple[float, Ducking | None]:
    if mix.ducking is None:
        return FULL, None
    return mix.ducking.level, duck(mix.ducking, voice=_voiced(mix, size), samples=size // SAMPLE)


def _layer_window(layer: Layer, sound: Sound, size: int, levels: tuple[float, float]) -> array[int]:
    if layer in LIVE:
        return _ramped(_window(sound, size), *levels)
    return _window(sound, size)


def pull(mix: Mix, size: int) -> tuple[bytes, Mix]:
    before, ducking = _ducked(mix, size)
    after = FULL if ducking is None else ducking.level
    moved = replace(mix, ducking=ducking)
    if queued(mix) < size:
        return b"", moved
    playing = {layer: sound for layer, sound in mix.layers.items() if not _waits(layer, sound, size)}
    windows = [_layer_window(layer, sound, size, (before, after)) for layer, sound in playing.items()]
    return _summed(windows), replace(
        moved, layers={**mix.layers, **{layer: _after(sound, size) for layer, sound in playing.items()}}
    )


def retuned(mix: Mix, *, ducking: DuckingRules, held: int) -> Mix:
    tuned = None if mix.ducking is None else replace(mix.ducking, rules=ducking)
    return replace(mix, ducking=tuned, held=held)
