from array import array

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.abilities.mix.domain.ducking import DuckingRules
from voice_bridge.features.speaking.abilities.mix.domain.mixing import (
    Layer,
    Mix,
    empty_mix,
    pull,
    queue,
    queued,
    retuned,
    stop,
)

SOUND = st.lists(st.integers(min_value=-32768, max_value=32767), max_size=12).map(
    lambda values: array("h", values).tobytes()
)
FRAME = st.integers(min_value=1, max_value=6).map(lambda samples: samples * 2)
LAYER = st.sampled_from([Layer.VOICE, Layer.CLIP])
HELD = st.integers(min_value=0, max_value=24)


def mix_of(sounds: list[tuple[Layer, bytes]]) -> Mix:
    mix = empty_mix(ducking=None, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def drained(mix: Mix, size: int) -> bytes:
    pulled, frame = b"", b"-"
    while frame:
        frame, mix = pull(mix, size)
        pulled += frame
    return pulled


@given(st.lists(SOUND), FRAME)
def test_one_layer_plays_its_sounds_unchanged_one_after_the_other(sounds: list[bytes], size: int) -> None:
    whole = b"".join(sounds)
    assert drained(mix_of([(Layer.VOICE, pcm) for pcm in sounds]), size) == whole[: len(whole) - len(whole) % size]


@given(st.lists(st.tuples(LAYER, SOUND)), FRAME)
def test_every_whole_frame_queued_is_pulled(sounds: list[tuple[Layer, bytes]], size: int) -> None:
    mix = mix_of(sounds)
    assert len(drained(mix, size)) == queued(mix) - queued(mix) % size


@given(st.lists(st.tuples(LAYER, SOUND)), FRAME)
def test_a_frame_pulled_leaves_one_frame_less_queued(sounds: list[tuple[Layer, bytes]], size: int) -> None:
    mix = mix_of(sounds)
    frame, rest = pull(mix, size)
    assert queued(rest) == queued(mix) - len(frame)


def tools_of(sounds: list[bytes], held: int) -> Mix:
    mix = empty_mix(ducking=None, held=held)
    for pcm in sounds:
        mix = queue(mix, Layer.TOOLS, pcm)
    return mix


@given(st.lists(SOUND), HELD)
def test_the_tools_never_hold_more_than_their_bound(sounds: list[bytes], held: int) -> None:
    assert queued(tools_of(sounds, held)) <= held


@given(st.lists(st.tuples(LAYER, SOUND)), SOUND)
def test_stopping_the_turn_leaves_only_the_tools(sounds: list[tuple[Layer, bytes]], tools: bytes) -> None:
    assert queued(stop(queue(mix_of(sounds), Layer.TOOLS, tools), Layer.VOICE)) == len(tools)


RULES = st.builds(
    DuckingRules,
    lowered=st.floats(min_value=0.0, max_value=0.99),
    drop=st.integers(min_value=1, max_value=100),
    fade=st.integers(min_value=1, max_value=100),
    quiet=st.integers(min_value=0, max_value=100),
    rise=st.integers(min_value=1, max_value=100),
)


@given(st.lists(st.tuples(LAYER, SOUND)), RULES, HELD)
def test_retuning_never_changes_what_is_queued(
    sounds: list[tuple[Layer, bytes]], rules: DuckingRules, held: int
) -> None:
    mix = mix_of(sounds)
    assert queued(retuned(mix, ducking=rules, held=held)) == queued(mix)
