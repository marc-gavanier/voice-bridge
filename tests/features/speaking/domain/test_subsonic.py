from voice_bridge.features.speaking.domain.subsonic import (
    Song,
    SubsonicRefused,
    authenticated,
    label_of,
    random_songs_query,
    songs_of,
    transcoding_query,
)


def answer(body: object) -> object:
    return {"subsonic-response": body}


def random_songs(*songs: object) -> object:
    return answer({"status": "ok", "version": "1.16.1", "randomSongs": {"song": list(songs)}})


WORD = "sesame"

JAZZ = {"id": "s1", "title": "So What", "artist": "Miles Davis", "duration": 562}


def test_the_token_is_the_md5_of_the_password_and_the_salt() -> None:
    assert dict(authenticated(user="marc", password=WORD, salt="c19b2d", client="voice-bridge"))["t"] == (
        "26719a1196d2a940705a59634eb18eab"
    )


def test_the_query_names_the_user_the_salt_the_version_the_client_and_json() -> None:
    assert dict(authenticated(user="marc", password=WORD, salt="c19b2d", client="voice-bridge")) == {
        "u": "marc",
        "t": "26719a1196d2a940705a59634eb18eab",
        "s": "c19b2d",
        "v": "1.16.1",
        "c": "voice-bridge",
        "f": "json",
    }


def test_the_password_itself_is_never_in_the_query() -> None:
    query = authenticated(user="marc", password=WORD, salt="c19b2d", client="voice-bridge")
    assert WORD not in {value for _, value in query}


def test_random_songs_are_read_with_their_id_title_and_artist() -> None:
    assert songs_of(random_songs(JAZZ)) == (Song(id="s1", title="So What", artist="Miles Davis"),)


def test_a_song_without_an_artist_is_kept_without_one() -> None:
    assert songs_of(random_songs({"id": "s2", "title": "Untitled"})) == (Song(id="s2", title="Untitled", artist=None),)


def test_a_song_without_an_id_is_left_out() -> None:
    assert songs_of(random_songs({"title": "Lost"}, JAZZ)) == (Song(id="s1", title="So What", artist="Miles Davis"),)


def test_a_song_whose_title_is_not_a_text_is_left_out() -> None:
    assert songs_of(random_songs({"id": "s3", "title": 3})) == ()


def test_an_artist_that_is_not_a_text_counts_as_none() -> None:
    assert songs_of(random_songs({"id": "s4", "title": "Blue", "artist": 4})) == (
        Song(id="s4", title="Blue", artist=None),
    )


def test_songs_that_are_not_a_list_give_no_song() -> None:
    assert songs_of(answer({"status": "ok", "randomSongs": {"song": "s1"}})) == ()


def test_an_empty_library_gives_no_song() -> None:
    assert songs_of(answer({"status": "ok", "randomSongs": {}})) == ()


def test_a_failed_answer_is_refused_with_the_servers_message() -> None:
    failed = answer({"status": "failed", "error": {"code": 40, "message": "Wrong username or password"}})
    assert songs_of(failed) == SubsonicRefused(reason="the server refused: Wrong username or password (40)")


def test_a_failed_answer_without_its_error_is_refused_all_the_same() -> None:
    assert songs_of(answer({"status": "failed"})) == SubsonicRefused(reason="the server refused without saying why")


def test_an_answer_that_is_not_subsonic_is_refused() -> None:
    assert songs_of({"error": "not found"}) == SubsonicRefused(reason="the answer is not a Subsonic response")


def test_a_song_is_labelled_with_its_artist_and_title() -> None:
    assert label_of(Song(id="s1", title="So What", artist="Miles Davis")) == "Miles Davis - So What"


def test_a_song_without_an_artist_is_labelled_with_its_title() -> None:
    assert label_of(Song(id="s2", title="Untitled", artist=None)) == "Untitled"


def test_random_songs_are_asked_by_batches_of_the_size_set() -> None:
    assert random_songs_query(size=50, genre=None, from_year=None, to_year=None, music_folder_id=None) == (
        ("size", "50"),
    )


def test_random_songs_are_asked_with_every_filter_set() -> None:
    assert random_songs_query(size=10, genre="Jazz", from_year=1959, to_year=1969, music_folder_id="2") == (
        ("size", "10"),
        ("genre", "Jazz"),
        ("fromYear", "1959"),
        ("toYear", "1969"),
        ("musicFolderId", "2"),
    )


def test_a_stream_is_left_to_the_server_without_a_format_or_bit_rate() -> None:
    assert transcoding_query(stream_format=None, max_bit_rate=None) == ()


def test_a_stream_is_asked_in_the_format_and_bit_rate_set() -> None:
    assert transcoding_query(stream_format="opus", max_bit_rate=96) == (("format", "opus"), ("maxBitRate", "96"))
