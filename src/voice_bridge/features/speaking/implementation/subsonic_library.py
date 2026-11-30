import secrets
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import httpx
from pydantic import JsonValue, TypeAdapter, ValidationError

from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable
from voice_bridge.features.speaking.domain.subsonic import (
    Query,
    Song,
    SubsonicRefused,
    authenticated,
    label_of,
    songs_of,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from voice_bridge.features.speaking.domain.ports import Decoder

CLIENT: Final = "voice-bridge"
JSON: Final = TypeAdapter[JsonValue](JsonValue)


def subsonic_client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)


def _salt() -> str:
    return secrets.token_hex(8)


def _hidden(frame: bytes | AudioUnreadable, location: str, shown: str) -> bytes | AudioUnreadable:
    match frame:
        case AudioUnreadable(reason=reason):
            return AudioUnreadable(reason=reason.replace(location, shown))
        case pcm:
            return pcm


@dataclass(slots=True, kw_only=True)
class SubsonicLibrary:
    url: str
    user: str
    password: str
    filters: Query
    transcoding: Query
    http: httpx.Client
    decode: Decoder
    rate: int
    salt: Callable[[], str] = _salt
    queue: tuple[Song, ...] = field(default=(), init=False)

    def _host(self) -> str:
        return httpx.URL(self.url).host

    def _endpoint(self, name: str) -> str:
        return f"{self.url.rstrip('/')}/rest/{name}"

    def _signed(self, *extra: tuple[str, str]) -> Query:
        return (*authenticated(user=self.user, password=self.password, salt=self.salt(), client=CLIENT), *extra)

    def _answer(self) -> JsonValue | AudioRefused:
        try:
            response = self.http.get(self._endpoint("getRandomSongs"), params=self._signed(*self.filters))
        except httpx.HTTPError as error:
            return AudioRefused(reason=f"{self._host()} cannot be reached: {type(error).__name__}")
        if response.is_error:
            return AudioRefused(reason=f"{self._host()} answered HTTP {response.status_code}")
        try:
            return JSON.validate_json(response.content)
        except ValidationError:
            return AudioRefused(reason=f"{self._host()} answered something that is not JSON")

    def _batch(self) -> tuple[Song, ...] | AudioRefused:
        match self._answer():
            case AudioRefused() as refused:
                return refused
            case answer:
                pass
        match songs_of(answer):
            case SubsonicRefused(reason=reason):
                return AudioRefused(reason=f"{self._host()}: {reason}")
            case ():
                return AudioRefused(reason=f"{self._host()} has no song to play")
            case songs:
                return songs

    def _frames(self, song: Song) -> Iterator[bytes | AudioUnreadable]:
        shown = self._endpoint("stream")
        location = str(httpx.URL(shown, params=self._signed(("id", song.id), *self.transcoding)))
        return (_hidden(frame, location, shown) for frame in self.decode(location, self.rate))

    def find(self, asked: str, /) -> Audio | AudioRefused:
        return AudioRefused(reason=f"{self._host()} is a music library and plays no file: {asked}")

    def pick(self) -> Audio | AudioRefused:
        match self.queue or self._batch():
            case AudioRefused() as refused:
                return refused
            case songs:
                pass
        first, *rest = songs
        self.queue = tuple(rest)
        return Audio(name=label_of(first), frames=self._frames(first), live=False)
