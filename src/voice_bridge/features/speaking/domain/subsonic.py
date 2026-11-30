import hashlib
from dataclasses import dataclass
from typing import Final, TypeIs

API_VERSION: Final = "1.16.1"

type Query = tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Song:
    id: str
    title: str
    artist: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SubsonicRefused:
    reason: str


def authenticated(*, user: str, password: str, salt: str, client: str) -> Query:
    token = hashlib.md5(
        (password + salt).encode(),
        usedforsecurity=False,  # pragma: no mutate
    ).hexdigest()
    return (("u", user), ("t", token), ("s", salt), ("v", API_VERSION), ("c", client), ("f", "json"))


def _present(*pairs: tuple[str, object]) -> Query:
    return tuple((key, str(value)) for key, value in pairs if value is not None)


def random_songs_query(
    *, size: int, genre: str | None, from_year: int | None, to_year: int | None, music_folder_id: str | None
) -> Query:
    return _present(
        ("size", size),
        ("genre", genre),
        ("fromYear", from_year),
        ("toYear", to_year),
        ("musicFolderId", music_folder_id),
    )


def transcoding_query(*, stream_format: str | None, max_bit_rate: int | None) -> Query:
    return _present(("format", stream_format), ("maxBitRate", max_bit_rate))


def _song(item: object) -> Song | None:
    match item:
        case {"id": str() as identifier, "title": str() as title, "artist": str() as artist}:
            return Song(id=identifier, title=title, artist=artist)
        case {"id": str() as identifier, "title": str() as title}:
            return Song(id=identifier, title=title, artist=None)
        case _:
            return None


def _is_listing(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _songs(items: object) -> tuple[Song, ...]:
    listed = items if _is_listing(items) else []
    return tuple(song for song in map(_song, listed) if song is not None)


def songs_of(body: object) -> tuple[Song, ...] | SubsonicRefused:
    match body:
        case {"subsonic-response": {"status": "ok", "randomSongs": {"song": object() as items}}}:
            return _songs(items)
        case {"subsonic-response": {"status": "ok"}}:
            return ()
        case {"subsonic-response": {"status": "failed", "error": {"code": int() as code, "message": str() as message}}}:
            return SubsonicRefused(reason=f"the server refused: {message} ({code})")
        case {"subsonic-response": {"status": "failed"}}:
            return SubsonicRefused(reason="the server refused without saying why")
        case _:
            return SubsonicRefused(reason="the answer is not a Subsonic response")


def label_of(song: Song) -> str:
    return song.title if song.artist is None else f"{song.artist} - {song.title}"
