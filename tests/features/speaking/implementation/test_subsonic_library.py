import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import count

import httpx
import pytest

from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable
from voice_bridge.features.speaking.implementation.subsonic_library import SubsonicLibrary, subsonic_client

RATE = 48000
SERVER = "https://navidrome.example.org"
WORD = "sesame"

SO_WHAT = {"id": "s1", "title": "So What", "artist": "Miles Davis"}
BLUE = {"id": "s2", "title": "Blue in Green", "artist": "Miles Davis"}


@dataclass
class RecordingDecoder:
    asked: list[tuple[str, int]] = field(default_factory=list)

    def __call__(self, location: str, rate: int, /) -> Iterator[bytes | AudioUnreadable]:
        self.asked.append((location, rate))
        return iter([b"\x01\x00"])


def failing_decoder(location: str, rate: int, /) -> Iterator[bytes | AudioUnreadable]:
    return iter([AudioUnreadable(reason=f"cannot open {location} at {rate} Hz")])


@dataclass
class Server:
    songs: list[dict[str, str]]
    asked: list[httpx.URL] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request.url)
        body = {"subsonic-response": {"status": "ok", "randomSongs": {"song": self.songs}}}
        return httpx.Response(200, json=body, request=request)


@dataclass
class Salts:
    given: Iterator[int] = field(default_factory=count)

    def __call__(self) -> str:
        return f"salt{next(self.given)}"


def library(
    handler: httpx.MockTransport,
    decoder: RecordingDecoder | None = None,
    *,
    filters: tuple[tuple[str, str], ...] = (),
) -> SubsonicLibrary:
    return SubsonicLibrary(
        url=SERVER,
        user="marc",
        password=WORD,
        filters=filters,
        transcoding=(("format", "opus"),),
        http=httpx.Client(transport=handler),
        decode=decoder or RecordingDecoder(),
        rate=RATE,
        salt=Salts(),
    )


def serving(*songs: dict[str, str]) -> tuple[Server, httpx.MockTransport]:
    server = Server(songs=list(songs))
    return server, httpx.MockTransport(server)


def answering(response: httpx.Response) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: response)


def unreachable(request: httpx.Request) -> httpx.Response:
    message = "connection refused"
    raise httpx.ConnectError(message, request=request)


def picked(source: SubsonicLibrary) -> Audio:
    match source.pick():
        case AudioRefused(reason=reason):
            pytest.fail(reason)
        case audio:
            return audio


def refusal(source: SubsonicLibrary) -> str:
    match source.pick():
        case AudioRefused(reason=reason):
            return reason
        case audio:
            pytest.fail(f"{audio.name} was picked")


def picked_twice(source: SubsonicLibrary) -> None:
    _ = picked(source)
    _ = picked(source)


def test_the_song_picked_is_named_after_its_artist_and_title() -> None:
    _, handler = serving(SO_WHAT)
    assert picked(library(handler)).name == "Miles Davis - So What"


def test_the_songs_of_one_batch_are_played_before_another_is_asked() -> None:
    server, handler = serving(SO_WHAT, BLUE)
    picked_twice(library(handler))
    assert len(server.asked) == 1


def test_another_batch_is_asked_once_the_last_one_is_played() -> None:
    server, handler = serving(SO_WHAT)
    picked_twice(library(handler))
    assert len(server.asked) == 2


def test_random_songs_are_asked_of_the_subsonic_endpoint() -> None:
    server, handler = serving(SO_WHAT)
    _ = picked(library(handler))
    assert server.asked[0].path == "/rest/getRandomSongs"


def test_random_songs_are_asked_with_the_filters_set() -> None:
    server, handler = serving(SO_WHAT)
    _ = picked(library(handler, filters=(("genre", "Jazz"),)))
    assert server.asked[0].params["genre"] == "Jazz"


def test_random_songs_are_asked_with_a_token_rather_than_the_password() -> None:
    server, handler = serving(SO_WHAT)
    _ = picked(library(handler))
    assert WORD not in str(server.asked[0])


def test_the_song_gives_the_frames_of_its_stream() -> None:
    _, handler = serving(SO_WHAT)
    assert list(picked(library(handler)).frames) == [b"\x01\x00"]


def test_the_song_is_decoded_from_its_stream_at_the_rate_of_the_source() -> None:
    _, handler = serving(SO_WHAT)
    decoder = RecordingDecoder()
    _ = picked(library(handler, decoder))
    assert decoder.asked[0][1] == RATE


def stream_of(decoder: RecordingDecoder) -> httpx.URL:
    return httpx.URL(decoder.asked[-1][0])


def test_the_stream_is_asked_of_the_subsonic_endpoint_for_the_song() -> None:
    _, handler = serving(SO_WHAT)
    decoder = RecordingDecoder()
    _ = picked(library(handler, decoder))
    assert (stream_of(decoder).path, stream_of(decoder).params["id"]) == ("/rest/stream", "s1")


def test_the_stream_is_asked_in_the_format_set() -> None:
    _, handler = serving(SO_WHAT)
    decoder = RecordingDecoder()
    _ = picked(library(handler, decoder))
    assert stream_of(decoder).params["format"] == "opus"


def test_each_request_is_signed_with_a_salt_of_its_own() -> None:
    _, handler = serving(SO_WHAT, BLUE)
    decoder = RecordingDecoder()
    picked_twice(library(handler, decoder))
    assert {httpx.URL(location).params["s"] for location, _ in decoder.asked} == {"salt1", "salt2"}


def test_the_song_is_not_live() -> None:
    _, handler = serving(SO_WHAT)
    assert not picked(library(handler)).live


def test_a_library_plays_no_file_asked() -> None:
    _, handler = serving(SO_WHAT)
    assert library(handler).find("/music/hold.mp3") == AudioRefused(
        reason="navidrome.example.org is a music library and plays no file: /music/hold.mp3"
    )


def test_a_library_without_songs_is_refused() -> None:
    _, handler = serving()
    assert "no song" in refusal(library(handler))


def test_a_refusal_of_the_server_is_refused_with_its_reason() -> None:
    failed = {"subsonic-response": {"status": "failed", "error": {"code": 40, "message": "Wrong username or password"}}}
    assert "Wrong username or password" in refusal(library(answering(httpx.Response(200, json=failed))))


def test_a_server_that_answers_an_http_error_is_unreadable() -> None:
    assert "HTTP 502" in refusal(library(answering(httpx.Response(502))))


def test_a_server_that_answers_something_else_than_json_is_unreadable() -> None:
    assert "not JSON" in refusal(library(answering(httpx.Response(200, text="<html>"))))


def test_a_server_that_cannot_be_reached_is_unreadable() -> None:
    assert "cannot be reached" in refusal(library(httpx.MockTransport(unreachable)))


def stream_failure() -> str:
    _, handler = serving(SO_WHAT)
    source = library(handler)
    source.decode = failing_decoder
    match list(picked(source).frames):
        case [AudioUnreadable(reason=reason)]:
            return reason
        case frames:
            pytest.fail(f"the stream gave {frames!r}")


def test_a_stream_that_fails_keeps_its_token_out_of_the_reason() -> None:
    assert "t=" not in stream_failure()


def test_a_stream_that_fails_still_says_where_it_failed() -> None:
    assert f"{SERVER}/rest/stream" in stream_failure()


def test_a_salt_is_sixteen_random_hexadecimal_digits_by_default() -> None:
    _, handler = serving(SO_WHAT)
    decoder = RecordingDecoder()
    _ = SubsonicLibrary(
        url=SERVER,
        user="marc",
        password=WORD,
        filters=(),
        transcoding=(),
        http=httpx.Client(transport=handler),
        decode=decoder,
        rate=RATE,
    ).pick()
    assert re.fullmatch(r"[0-9a-f]{16}", stream_of(decoder).params["s"])


def test_the_client_gives_up_on_a_request_after_the_timeout_set() -> None:
    assert subsonic_client(7.0).timeout == httpx.Timeout(7.0)
