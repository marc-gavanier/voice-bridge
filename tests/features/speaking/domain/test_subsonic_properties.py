import re

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.speaking.domain.subsonic import Song, SubsonicRefused, authenticated, songs_of

JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda children: st.lists(children) | st.dictionaries(st.text(), children),
)
SONG = st.fixed_dictionaries({"id": st.text(), "title": st.text()}, optional={"artist": st.text()})


def token(password: str, salt: str) -> str:
    return dict(authenticated(user="marc", password=password, salt=salt, client="voice-bridge"))["t"]


@given(st.text(), st.text())
def test_the_token_is_always_thirty_two_hexadecimal_digits(password: str, salt: str) -> None:
    assert re.fullmatch(r"[0-9a-f]{32}", token(password, salt))


@given(st.text(), st.text(min_size=1), st.text(min_size=1))
def test_another_salt_gives_another_token(password: str, salt: str, other: str) -> None:
    assert (token(password, salt) == token(password, other)) == (salt == other)


@given(JSON)
def test_any_answer_gives_songs_or_a_refusal(body: object) -> None:
    assert isinstance(songs_of({"subsonic-response": body}), tuple | SubsonicRefused)


@given(st.lists(SONG))
def test_every_well_formed_song_is_kept_in_order(songs: list[dict[str, str]]) -> None:
    read = songs_of({"subsonic-response": {"status": "ok", "randomSongs": {"song": songs}}})
    assert read == tuple(Song(id=song["id"], title=song["title"], artist=song.get("artist")) for song in songs)
