from array import array

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.speaking.abilities.mix.domain.ducking import DuckingRules
from voice_bridge.features.speaking.abilities.mix.domain.mixing import (
    SAMPLE,
    Layer,
    Mix,
    empty_mix,
    hear,
    pull,
    queue,
    stop,
    turn_paused,
)

scenarios("mixing.feature")

RATE = 100
RULES = DuckingRules(lowered=0.3, drop=20, fade=1000, quiet=200, rise=100)
LONG = 30.0


def samples(seconds: float) -> int:
    return round(seconds * RATE)


def sound(seconds: float) -> bytes:
    return array("h", [1000] * samples(seconds)).tobytes()


def passed(mix: Mix, seconds: float) -> Mix:
    for _ in range(samples(seconds)):
        _, mix = pull(mix, SAMPLE)
    return mix


def talking(mix: Mix, seconds: float) -> Mix:
    return passed(hear(mix, talking=True), seconds)


def quiet(mix: Mix, seconds: float) -> Mix:
    return passed(hear(mix, talking=False), seconds)


def played(mix: Mix, layer: Layer) -> float:
    return mix.layers[layer].position / SAMPLE / RATE


@pytest.fixture
def mix() -> Mix:
    return empty_mix(ducking=RULES, held=None)


@given("the hold music plays", target_fixture="mix")
def hold_music(mix: Mix) -> Mix:
    return queue(mix, Layer.MUSIC, sound(LONG))


@given("the tools sound", target_fixture="mix")
def tools(mix: Mix) -> Mix:
    return queue(mix, Layer.TOOLS, sound(LONG))


@given(parsers.parse("the tools sounded for {seconds:g} s"), target_fixture="mix")
def tools_sounded(mix: Mix, seconds: float) -> Mix:
    return passed(queue(mix, Layer.TOOLS, sound(seconds)), seconds)


@given("a clip plays", target_fixture="mix")
def clip(mix: Mix) -> Mix:
    return queue(mix, Layer.CLIP, sound(LONG))


@given(parsers.parse("a clip of {seconds:g} s plays"), target_fixture="mix")
def clip_of(mix: Mix, seconds: float) -> Mix:
    return queue(mix, Layer.CLIP, sound(seconds))


@given("the bridge talks", target_fixture="mix")
def bridge_talks(mix: Mix) -> Mix:
    return queue(mix, Layer.VOICE, sound(LONG))


@given("the bridge's next sentence follows it", target_fixture="mix")
def next_sentence(mix: Mix) -> Mix:
    return queue(mix, Layer.VOICE, sound(1.0))


@given(parsers.parse("the speaker talked for {seconds:g} s"), target_fixture="mix")
def speaker_talked(mix: Mix, seconds: float) -> Mix:
    return talking(mix, seconds)


@when(parsers.parse("{seconds:g} s pass"), target_fixture="mix")
def time_passes(mix: Mix, seconds: float) -> Mix:
    return passed(mix, seconds)


@when(parsers.parse("the speaker talks for {seconds:g} s"), target_fixture="mix")
def speaker_talks(mix: Mix, seconds: float) -> Mix:
    return talking(mix, seconds)


@when(parsers.parse("nobody speaks for {seconds:g} s"), target_fixture="mix")
def nobody_speaks(mix: Mix, seconds: float) -> Mix:
    return quiet(mix, seconds)


@when("the voice and the clip are stopped", target_fixture="mix")
def voice_and_clip_stopped(mix: Mix) -> Mix:
    return stop(mix, Layer.VOICE)


@then("what plays in turn is paused")
def in_turn_paused(mix: Mix) -> None:
    assert turn_paused(mix)


@then("what plays in turn is not paused")
def in_turn_not_paused(mix: Mix) -> None:
    assert not turn_paused(mix)


@then(parsers.parse("the hold music plays at {level:g}"))
def music_at(mix: Mix, level: float) -> None:
    assert mix.levels[Layer.MUSIC].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the tools play at {level:g}"))
def tools_at(mix: Mix, level: float) -> None:
    assert mix.levels[Layer.TOOLS].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the clip plays at {level:g}"))
def clip_at(mix: Mix, level: float) -> None:
    assert mix.levels[Layer.CLIP].level == pytest.approx(level, abs=1e-6)


@then(parsers.parse("the clip has played {seconds:g} s"))
def clip_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Layer.CLIP) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the hold music has played {seconds:g} s"))
def music_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Layer.MUSIC) == pytest.approx(seconds, abs=1.5 / RATE)


@then(parsers.parse("the tools have played {seconds:g} s"))
def tools_played(mix: Mix, seconds: float) -> None:
    assert played(mix, Layer.TOOLS) == pytest.approx(seconds, abs=1.5 / RATE)


@then("the bridge has said nothing yet")
def bridge_silent(mix: Mix) -> None:
    assert mix.layers[Layer.VOICE].position == 0
