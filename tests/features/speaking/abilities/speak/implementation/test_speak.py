from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.speaking.abilities.speak.domain.ports import SynthesisFailed
from voice_bridge.features.speaking.abilities.speak.implementation.speak import (
    sentences_of,
    voice_of,
    voice_streamed,
)

SAMPLES = b"\x10\x00\xf0\xff"


def test_a_reply_becomes_sentences_written_for_the_ear() -> None:
    assert sentences_of("**Alright**, I am looking into it. See [the docs](https://x.y) right now.") == (
        "Alright, I am looking into it.",
        "See the docs right now.",
    )


@dataclass(frozen=True)
class Voiced:
    fingerprint: str = "voiced"

    async def whole(self, _sentence: str) -> bytes | SynthesisFailed:
        return SAMPLES

    async def stream(self, _sentence: str, hear: Callable[[bytes], Awaitable[None]]) -> SynthesisFailed | None:
        await hear(SAMPLES)
        return None

    async def wait_until_ready(self) -> None:
        pass


@dataclass(frozen=True)
class Voiceless:
    fingerprint: str = "voiceless"

    async def whole(self, sentence: str) -> bytes | SynthesisFailed:
        return SynthesisFailed(sentence=sentence, reason="ConnectError: All connection attempts failed")

    async def stream(self, sentence: str, _hear: Callable[[bytes], Awaitable[None]]) -> SynthesisFailed | None:
        return SynthesisFailed(sentence=sentence, reason="ConnectError: All connection attempts failed")

    async def wait_until_ready(self) -> None:
        pass


@dataclass
class Ear:
    heard: list[bytes] = field(default_factory=list)

    async def __call__(self, pcm: bytes) -> None:
        self.heard.append(pcm)


async def ignored(_pcm: bytes) -> None:
    pass


@pytest.mark.anyio
async def test_a_sentence_gets_the_whole_voice_of_the_synthesis() -> None:
    assert await voice_of(Voiced(), "Hello.") == SAMPLES


@pytest.mark.anyio
async def test_a_sentence_without_voice_is_skipped() -> None:
    assert await voice_of(Voiceless(), "Hello.") is None


@pytest.mark.anyio
async def test_a_streamed_sentence_is_heard_as_the_synthesis_streams_it() -> None:
    ear = Ear()
    _ = await voice_streamed(Voiced(), "Hello.", ear)
    assert ear.heard == [SAMPLES]


@pytest.mark.anyio
async def test_a_streamed_sentence_without_voice_tells_its_voice_failed() -> None:
    assert not await voice_streamed(Voiceless(), "Hello.", ignored)


@pytest.mark.anyio
async def test_a_streamed_sentence_without_voice_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    _ = await voice_streamed(Voiceless(), "Hello.", ignored)
    assert "no voice for 'Hello.': ConnectError: All connection attempts failed" in caplog.text


@pytest.mark.anyio
async def test_a_sentence_without_voice_is_logged_with_its_error(caplog: pytest.LogCaptureFixture) -> None:
    _ = await voice_of(Voiceless(), "Hello.")
    assert "no voice for 'Hello.': ConnectError: All connection attempts failed" in caplog.text


@pytest.mark.anyio
async def test_a_streamed_sentence_tells_its_voice_came_whole() -> None:
    assert await voice_streamed(Voiced(), "Hello.", ignored)
