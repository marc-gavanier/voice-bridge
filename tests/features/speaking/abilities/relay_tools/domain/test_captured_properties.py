from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import whole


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
