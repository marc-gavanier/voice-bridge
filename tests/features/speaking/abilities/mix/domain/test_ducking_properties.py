import pytest
from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.abilities.mix.domain.ducking import Ducking, DuckingRules, duck, heard

RULES = st.builds(
    DuckingRules,
    lowered=st.floats(min_value=0.0, max_value=0.95),
    drop=st.integers(min_value=1, max_value=10_000),
    fade=st.integers(min_value=1, max_value=100_000),
    quiet=st.integers(min_value=0, max_value=10_000),
    rise=st.integers(min_value=1, max_value=10_000),
)
SAMPLES = st.integers(min_value=0, max_value=200_000)
STEP = st.tuples(st.booleans(), st.booleans(), SAMPLES)


def after(ducking: Ducking, steps: list[tuple[bool, bool, int]]) -> Ducking:
    for talking, voice, samples in steps:
        ducking = duck(heard(ducking, talking=talking), voice=voice, samples=samples)
    return ducking


@given(RULES, st.lists(STEP))
def test_the_level_stays_between_silence_and_full(rules: DuckingRules, steps: list[tuple[bool, bool, int]]) -> None:
    assert 0.0 <= after(Ducking(rules=rules), steps).level <= 1.0


@given(RULES, st.lists(STEP), SAMPLES)
def test_a_voice_never_raises_the_level(rules: DuckingRules, steps: list[tuple[bool, bool, int]], samples: int) -> None:
    ducking = after(Ducking(rules=rules), steps)
    assert duck(ducking, voice=True, samples=samples).level <= ducking.level


@given(RULES, st.lists(STEP), SAMPLES)
def test_quiet_never_lowers_the_level(rules: DuckingRules, steps: list[tuple[bool, bool, int]], samples: int) -> None:
    ducking = heard(after(Ducking(rules=rules), steps), talking=False)
    assert duck(ducking, voice=False, samples=samples).level >= ducking.level


@given(RULES, st.lists(STEP), st.tuples(st.booleans(), SAMPLES, SAMPLES))
def test_a_stretch_split_in_two_lands_on_the_same_level(
    rules: DuckingRules, steps: list[tuple[bool, bool, int]], stretch: tuple[bool, int, int]
) -> None:
    ducking = after(Ducking(rules=rules), steps)
    voice, first, second = stretch
    split = duck(duck(ducking, voice=voice, samples=first), voice=voice, samples=second)
    assert split.level == pytest.approx(duck(ducking, voice=voice, samples=first + second).level, abs=1e-9)
