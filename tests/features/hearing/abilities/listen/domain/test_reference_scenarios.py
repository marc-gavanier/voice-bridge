import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.hearing.abilities.listen.domain.reference import (
    NOTHING_PLAYED,
    Alignment,
    Timeline,
    heard,
    played,
)

scenarios("reference.feature")

RATE = 100
ALIGNMENT = Alignment(rate=RATE, delay=0.5, jitter=0.06)
SILENCE = "silence"


def samples(seconds: float) -> int:
    return round(seconds * RATE)


def sound(name: str, seconds: float) -> bytes:
    value = 0 if name == SILENCE else ord(name)
    return value.to_bytes(2, "little") * samples(seconds)


def name_of(pcm: bytes) -> str:
    return chr(int.from_bytes(pcm[:2], "little"))


def sound_of(part: str) -> bytes:
    name, length = part.split(" for ")
    return sound(name, float(length.removesuffix(" s")))


def reference_of(description: str) -> bytes:
    return b"".join(sound_of(part.removeprefix("then ")) for part in description.split(", "))


@pytest.fixture
def timeline() -> Timeline:
    return NOTHING_PLAYED


@given("nothing was played", target_fixture="timeline")
def nothing_played() -> Timeline:
    return NOTHING_PLAYED


@given(parsers.parse("the bridge played {name} for {seconds:g} s at {at:g} s"), target_fixture="timeline")
def bridge_played(timeline: Timeline, name: str, seconds: float, at: float) -> Timeline:
    return played(timeline, sound(name, seconds), at, ALIGNMENT)


@given(parsers.parse("the speaker was heard for {seconds:g} s at {at:g} s"), target_fixture="timeline")
def speaker_was_heard(timeline: Timeline, seconds: float, at: float) -> Timeline:
    return heard(timeline, sound(SILENCE, seconds), at, ALIGNMENT)[0]


@when(parsers.parse("the speaker is heard for {seconds:g} s at {at:g} s"), target_fixture="reference")
def speaker_is_heard(timeline: Timeline, seconds: float, at: float) -> bytes:
    return heard(timeline, sound(SILENCE, seconds), at, ALIGNMENT)[1]


@then(parsers.parse("the reference is {description}"))
def reference_is(reference: bytes, description: str) -> None:
    assert reference == reference_of(description)


@then(parsers.parse("the bridge remembers {names}"))
def bridge_remembers(timeline: Timeline, names: str) -> None:
    assert tuple(name_of(piece.pcm) for piece in timeline.played) == tuple(names.removesuffix(" alone").split(" and "))
