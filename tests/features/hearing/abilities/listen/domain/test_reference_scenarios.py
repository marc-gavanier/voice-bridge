from dataclasses import replace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from voice_bridge.features.hearing.abilities.listen.domain.reference import (
    NOTHING_PLAYED,
    Alignment,
    Recent,
    Timeline,
    heard,
    played,
    recent,
)

scenarios("reference.feature")

RATE = 100
ALIGNMENT = Alignment(rate=RATE, delay=0.5, jitter=0.06, history=0.0)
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


def names_of(names: str) -> tuple[str, ...]:
    if names == "nothing":
        return ()
    return tuple(names.removesuffix(" alone").split(" and "))


def heard_of(taken: Recent | None) -> bytes:
    return b"" if taken is None else taken.heard


def played_of(taken: Recent | None) -> bytes:
    return b"" if taken is None else taken.played


def reference_of(description: str) -> bytes:
    return b"".join(sound_of(part.removeprefix("then ")) for part in description.split(", "))


@pytest.fixture
def timeline() -> Timeline:
    return NOTHING_PLAYED


@pytest.fixture
def alignment() -> Alignment:
    return ALIGNMENT


@given(parsers.parse("the bridge keeps {seconds:g} s of what it heard and played"), target_fixture="alignment")
def bridge_keeps(seconds: float) -> Alignment:
    return replace(ALIGNMENT, history=seconds)


@given("nothing was played", target_fixture="timeline")
def nothing_played() -> Timeline:
    return NOTHING_PLAYED


@given(parsers.parse("the bridge played {name} for {seconds:g} s at {at:g} s"), target_fixture="timeline")
def bridge_played(timeline: Timeline, alignment: Alignment, name: str, seconds: float, at: float) -> Timeline:
    return played(timeline, sound(name, seconds), at, alignment)


@given(parsers.parse("the speaker was heard for {seconds:g} s at {at:g} s"), target_fixture="timeline")
def speaker_was_heard(timeline: Timeline, alignment: Alignment, seconds: float, at: float) -> Timeline:
    return heard(timeline, sound(SILENCE, seconds), at, alignment)[0]


@given(parsers.parse("the speaker was heard as {name} for {seconds:g} s at {at:g} s"), target_fixture="timeline")
def speaker_was_heard_as(timeline: Timeline, alignment: Alignment, name: str, seconds: float, at: float) -> Timeline:
    return heard(timeline, sound(name, seconds), at, alignment)[0]


@when(parsers.parse("the speaker is heard for {seconds:g} s at {at:g} s"), target_fixture="reference")
def speaker_is_heard(timeline: Timeline, alignment: Alignment, seconds: float, at: float) -> bytes:
    return heard(timeline, sound(SILENCE, seconds), at, alignment)[1]


@when(
    parsers.parse("the bridge takes the latest {heard_seconds:g} s heard and {played_seconds:g} s played"),
    target_fixture="taken",
)
def bridge_takes(timeline: Timeline, heard_seconds: float, played_seconds: float) -> Recent | None:
    return recent(timeline, heard_seconds, played_seconds, RATE)


@then(parsers.parse("the reference is {description}"))
def reference_is(reference: bytes, description: str) -> None:
    assert reference == reference_of(description)


@then(parsers.parse("the bridge remembers {names}"))
def bridge_remembers(timeline: Timeline, names: str) -> None:
    assert tuple(name_of(piece.pcm) for piece in timeline.played) == tuple(names.removesuffix(" alone").split(" and "))


@then(parsers.parse("what was heard is {description}"))
def what_was_heard(taken: Recent | None, description: str) -> None:
    assert taken == Recent(heard=reference_of(description), played=played_of(taken))


@then(parsers.parse("what was played is {description}"))
def what_was_played(taken: Recent | None, description: str) -> None:
    assert taken == Recent(heard=heard_of(taken), played=reference_of(description))


@then("there is nothing to follow")
def nothing_to_follow(taken: Recent | None) -> None:
    assert taken is None


@then(parsers.parse("the bridge keeps what it heard of {names}"))
def bridge_keeps_what_it_heard(timeline: Timeline, names: str) -> None:
    assert tuple(name_of(piece.pcm) for piece in timeline.heard) == names_of(names)
