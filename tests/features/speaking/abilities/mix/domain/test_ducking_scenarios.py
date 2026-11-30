import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.speaking.abilities.mix.domain.ducking import Ducking, DuckingRules, duck, heard, unducked

scenarios("ducking.feature")

RATE = 100
RULES = DuckingRules(lowered=0.3, drop=20, fade=1000, quiet=200, rise=100)


def samples(seconds: float) -> int:
    return round(seconds * RATE)


def speaker_talking(ducking: Ducking, seconds: float) -> Ducking:
    return duck(heard(ducking, talking=True), voice=False, samples=samples(seconds))


def bridge_talking(ducking: Ducking, seconds: float) -> Ducking:
    return duck(ducking, voice=True, samples=samples(seconds))


def nobody_speaking(ducking: Ducking, seconds: float) -> Ducking:
    return duck(heard(ducking, talking=False), voice=False, samples=samples(seconds))


@given("the tools play at full level", target_fixture="ducking")
def full_level() -> Ducking:
    return unducked(RULES)


@given(parsers.parse("the speaker talked for {seconds:g} s over the tools"), target_fixture="ducking")
def speaker_talked(seconds: float) -> Ducking:
    return speaker_talking(unducked(RULES), seconds)


@given(parsers.parse("nobody spoke for {seconds:g} s"), target_fixture="ducking")
def nobody_spoke(ducking: Ducking, seconds: float) -> Ducking:
    return nobody_speaking(ducking, seconds)


@given(parsers.parse("the bridge spoke for {seconds:g} s"), target_fixture="ducking")
def bridge_spoke(ducking: Ducking, seconds: float) -> Ducking:
    return bridge_talking(ducking, seconds)


@when(parsers.parse("the speaker talks for {seconds:g} s"), target_fixture="ducking")
def speaker_talks(ducking: Ducking, seconds: float) -> Ducking:
    return speaker_talking(ducking, seconds)


@when(parsers.parse("the bridge talks for {seconds:g} s"), target_fixture="ducking")
def bridge_talks(ducking: Ducking, seconds: float) -> Ducking:
    return bridge_talking(ducking, seconds)


@when(parsers.parse("nobody speaks for {seconds:g} s"), target_fixture="ducking")
def nobody_speaks(ducking: Ducking, seconds: float) -> Ducking:
    return nobody_speaking(ducking, seconds)


@when(
    parsers.parse("the speaker goes on talking while the bridge is silent for {seconds:g} s"),
    target_fixture="ducking",
)
def speaker_goes_on(ducking: Ducking, seconds: float) -> Ducking:
    return duck(ducking, voice=False, samples=samples(seconds))


@then(parsers.parse("the tools play at {level:g}"))
def tools_play_at(ducking: Ducking, level: float) -> None:
    assert ducking.level == pytest.approx(level)
