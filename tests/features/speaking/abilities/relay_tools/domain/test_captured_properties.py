import itertools
import math
from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import TOLD_EVERY, telling, whole


def joined(chunks: list[bytes]) -> tuple[bytes, bytes]:
    def step(kept: tuple[bytes, bytes], chunk: bytes) -> tuple[bytes, bytes]:
        pcm, rest = whole(kept[1], chunk)
        return kept[0] + pcm, rest

    return reduce(step, chunks, (b"", b""))


@given(st.lists(st.binary(max_size=9)))
def test_every_byte_captured_comes_out_in_order(chunks: list[bytes]) -> None:
    assert b"".join(joined(chunks)) == b"".join(chunks)


@given(st.lists(st.binary(max_size=9)))
def test_only_whole_samples_come_out(chunks: list[bytes]) -> None:
    assert len(joined(chunks)[0]) % 2 == 0


def told(moments: list[float]) -> list[float]:
    def step(tellings: list[float], at: float) -> list[float]:
        return [*tellings, at] if telling(tellings[-1], at) else tellings

    return reduce(step, sorted(moments), [-math.inf])[1:]


def too_close(tellings: list[float]) -> list[float]:
    return [later - earlier for earlier, later in itertools.pairwise(tellings) if later - earlier < TOLD_EVERY]


@given(st.lists(st.floats(min_value=0.0, max_value=100.0)))
def test_sounds_are_never_told_closer_than_the_interval(moments: list[float]) -> None:
    assert too_close(told(moments)) == []
