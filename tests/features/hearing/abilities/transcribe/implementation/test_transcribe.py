from collections.abc import AsyncIterator
from dataclasses import dataclass

import anyio
import pytest
from anyio.abc import ObjectSendStream

from voice_bridge.features.hearing.abilities.transcribe.domain.ports import OwnWords, Report, SpeechRecognizer
from voice_bridge.features.hearing.abilities.transcribe.domain.transcript import Transcript
from voice_bridge.features.hearing.abilities.transcribe.implementation.transcribe import (
    Transcription,
    transcribe_utterances,
)
from voice_bridge.features.hearing.domain.noise import Hallucinations

pytestmark = pytest.mark.anyio


@dataclass(frozen=True)
class SayingRecognizer:
    words: str

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=self.words, scores=f"{len(pcm)} bytes at {rate} Hz in {language}")


@dataclass(frozen=True)
class EchoingRecognizer:
    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=f"{len(pcm)} {rate} {language}", scores="")


def none_said(_text: str, /) -> bool:
    return False


def said_by_the_bridge(text: str, /) -> bool:
    return text == "Looking in your notes."


def transcription(words: str, own_words: OwnWords = none_said) -> Transcription:
    return transcription_by(SayingRecognizer(words), own_words)


def transcription_by(recognizer: SpeechRecognizer, own_words: OwnWords = none_said) -> Transcription:
    return Transcription(
        recognizer=recognizer,
        rate=48000,
        language="fr",
        hallucinations=Hallucinations(texts=frozenset({"thank you"}), prefixes=()),
        own_words=own_words,
    )


async def one_utterance() -> AsyncIterator[bytes]:
    yield bytes(48000 * 2)


def reporting_to(sent: ObjectSendStream[tuple[str, bool]]) -> Report:
    async def report(text: str, *, noise: bool) -> None:
        await sent.send((text, noise))

    return report


async def reported_by(transcribing: Transcription) -> tuple[str, bool]:
    sent, received = anyio.create_memory_object_stream[tuple[str, bool]](1)
    async with sent, received:
        await transcribe_utterances(transcribing, one_utterance(), reporting_to(sent))
        return received.receive_nowait()


async def reported(words: str) -> tuple[str, bool]:
    return await reported_by(transcription(words))


async def test_an_utterance_is_reported_as_its_text() -> None:
    assert await reported("How far along are you?") == ("How far along are you?", False)


async def test_a_hallucination_is_reported_as_noise() -> None:
    assert await reported("Thank you.") == ("Thank you.", True)


async def test_the_recognizer_hears_the_utterance_at_its_rate_in_the_language() -> None:
    assert await reported_by(transcription_by(EchoingRecognizer())) == ("96000 48000 fr", False)


async def test_the_bridges_own_words_heard_back_are_reported_as_noise() -> None:
    assert await reported_by(transcription("Looking in your notes.", said_by_the_bridge)) == (
        "Looking in your notes.",
        True,
    )


async def test_the_speakers_words_are_not_taken_for_the_bridges_own() -> None:
    assert await reported_by(transcription("How far along are you?", said_by_the_bridge)) == (
        "How far along are you?",
        False,
    )


async def test_the_bridges_own_words_heard_back_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await reported_by(transcription("Looking in your notes.", said_by_the_bridge))
    assert "dropped 'Looking in your notes.', the bridge's own words heard back" in caplog.text
