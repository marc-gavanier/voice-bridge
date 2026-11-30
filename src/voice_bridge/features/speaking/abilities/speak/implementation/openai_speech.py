import math
import wave
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
import httpx
import stamina

from voice_bridge.features.speaking.abilities.speak.domain.ports import SynthesisFailed
from voice_bridge.libraries.audio.pcm import SAMPLE_BYTES, boost, resample, resampling
from voice_bridge.libraries.audio.wav import read

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from voice_bridge.features.speaking.abilities.speak.domain.ports import Effect, PostProcessing
    from voice_bridge.libraries.audio.pcm import Resampling, Unresampled

HEALTH_TIMEOUT: Final = 2.0
RATE_HEADER: Final = "X-Audio-Sample-Rate"
PCM_RATE: Final = 24000
SPEECH_ROUTE: Final = "/v1/audio/speech"
ADAPTER: Final = "openai-compatible"
LONGEST_WAIT_FOR_READINESS: Final = 0.5


class _NotReadyError(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class _Shaping:
    effect: Effect
    resampling: Resampling | Unresampled
    gain: float

    def push(self, pcm: bytes) -> bytes:
        return boost(self.resampling.push(self.effect.push(pcm)), self.gain)

    def end(self) -> bytes:
        return boost(self.resampling.push(self.effect.end()) + self.resampling.end(), self.gain)


def _whole_samples(pcm: bytes) -> tuple[bytes, bytes]:
    cut = len(pcm) - len(pcm) % SAMPLE_BYTES
    return pcm[:cut], pcm[cut:]


def _rate_of(response: httpx.Response) -> int:
    named = response.headers.get_list(RATE_HEADER)
    return int(named[0]) if named else PCM_RATE


def client(url: str, *, timeout: float, connect_timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=url, timeout=httpx.Timeout(timeout, connect=connect_timeout))


async def _hear_some(hear: Callable[[bytes], Awaitable[None]], pcm: bytes) -> None:
    if pcm:
        await hear(pcm)


def _failed(sentence: str, error: Exception) -> SynthesisFailed:
    return SynthesisFailed(sentence=sentence, reason=f"{type(error).__name__}: {error}")


async def health_answers(client: httpx.AsyncClient, health: str) -> bool:
    if not health:
        return True
    try:
        response = await client.get(health, timeout=HEALTH_TIMEOUT)
    except httpx.HTTPError:
        return False
    return response.is_success


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAICompatibleSpeech:
    client: httpx.AsyncClient
    model: str
    voice: str
    gain: float
    post_processing: PostProcessing
    rate: int
    health: str
    first_audio_timeout: float

    @property
    def fingerprint(self) -> str:
        return f"{ADAPTER} {self.model} {self.voice} {self.gain} {self.rate} {self.post_processing.fingerprint}"

    def _payload(self, sentence: str, response_format: str) -> dict[str, str | bool]:
        return {"model": self.model, "input": sentence, "voice": self.voice, "response_format": response_format}

    def _shaping(self, rate: int) -> _Shaping:
        return _Shaping(effect=self.post_processing(rate), resampling=resampling(rate, self.rate), gain=self.gain)

    async def whole(self, sentence: str) -> bytes | SynthesisFailed:
        try:
            response = (await self.client.post(SPEECH_ROUTE, json=self._payload(sentence, "wav"))).raise_for_status()
            pcm, rate = read(response.content)
            effect = self.post_processing(rate)
            processed = effect.push(pcm) + effect.end()
            return boost(resample(processed, from_rate=rate, to_rate=self.rate), self.gain)
        except (httpx.HTTPError, wave.Error, ValueError) as error:
            return _failed(sentence, error)

    async def stream(self, sentence: str, hear: Callable[[bytes], Awaitable[None]]) -> SynthesisFailed | None:
        payload = {**self._payload(sentence, "pcm"), "stream": True, "stream_format": "audio"}
        try:
            with anyio.fail_after(self.first_audio_timeout) as first_audio:
                async with self.client.stream("POST", SPEECH_ROUTE, json=payload) as response:
                    _ = response.raise_for_status()
                    shaping = self._shaping(_rate_of(response))
                    rest = b""
                    async for chunk in response.aiter_bytes():
                        first_audio.deadline = math.inf
                        whole, rest = _whole_samples(rest + chunk)
                        await _hear_some(hear, shaping.push(whole))
                    await _hear_some(hear, shaping.end())
        except (httpx.HTTPError, ValueError, TimeoutError) as error:
            return _failed(sentence, error)
        return None

    async def ready(self) -> bool:
        return await health_answers(self.client, self.health)

    async def wait_until_ready(self) -> None:
        async for attempt in stamina.retry_context(
            on=_NotReadyError, attempts=None, timeout=None, wait_max=LONGEST_WAIT_FOR_READINESS
        ):
            with attempt:
                if not await self.ready():
                    raise _NotReadyError


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechSetup:
    url: str
    timeout: float
    connect_timeout: float
    first_audio_timeout: float
    health: str
    model: str
    voice: str
    gain: float
    rate: int


@asynccontextmanager
async def openai_speech(setup: SpeechSetup, post_processing: PostProcessing) -> AsyncGenerator[OpenAICompatibleSpeech]:
    async with client(setup.url, timeout=setup.timeout, connect_timeout=setup.connect_timeout) as http:
        yield OpenAICompatibleSpeech(
            client=http,
            model=setup.model,
            voice=setup.voice,
            gain=setup.gain,
            post_processing=post_processing,
            rate=setup.rate,
            health=setup.health,
            first_audio_timeout=setup.first_audio_timeout,
        )


@asynccontextmanager
async def voice_readiness(url: str, health: Callable[[], str]) -> AsyncGenerator[Callable[[], Awaitable[bool]]]:
    async with httpx.AsyncClient(base_url=url) as http:

        async def ready() -> bool:
            return await health_answers(http, health())

        yield ready
