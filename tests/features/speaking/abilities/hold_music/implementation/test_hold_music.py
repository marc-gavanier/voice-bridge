from array import array
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import numpy as np
import pytest

from voice_bridge.features.speaking.abilities.hold_music.domain.ports import Speaker
from voice_bridge.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
from voice_bridge.features.speaking.domain.audio import Audio, AudioRefused, AudioUnreadable
from voice_bridge.features.speaking.domain.ports import AudioSource

pytestmark = pytest.mark.anyio

RATE = 2


class StoppedError(Exception):
    pass


@dataclass
class RecordedSpeaker:
    played: list[bytes] = field(default_factory=list)
    stops: int = 0
    held_back: list[int] = field(default_factory=list)

    def play(self, pcm: bytes) -> None:
        self.played.append(pcm)

    def stop(self) -> None:
        self.stops += 1

    def queued(self) -> int:
        return self.held_back.pop(0) if self.held_back else 0


@dataclass
class Clock:
    sleeps: int
    slept: list[float] = field(default_factory=list)

    async def __call__(self, seconds: float) -> None:
        if len(self.slept) == self.sleeps:
            raise StoppedError
        self.slept.append(seconds)


@dataclass
class Tracks:
    tracks: list[Callable[[], Iterator[bytes | AudioUnreadable]]]
    live: bool = False
    picked: list[str] = field(default_factory=list)

    def find(self, asked: str, /) -> Audio | AudioRefused:
        return AudioRefused(reason=asked)

    def pick(self) -> Audio | AudioRefused:
        name = f"track {len(self.picked) + 1}"
        self.picked.append(name)
        return Audio(name=name, frames=self.tracks[(len(self.picked) - 1) % len(self.tracks)](), live=self.live)


@dataclass
class Refusing:
    def find(self, asked: str, /) -> Audio | AudioRefused:
        return AudioRefused(reason=asked)

    def pick(self) -> Audio | AudioRefused:
        return AudioRefused(reason="the folder holds no audio file")


def pcm(*samples: int) -> bytes:
    return array("h", samples).tobytes()


def frames(*pieces: bytes) -> Callable[[], Iterator[bytes | AudioUnreadable]]:
    return lambda: iter(pieces)


def failing_after(*pieces: bytes) -> Callable[[], Iterator[bytes | AudioUnreadable]]:
    return lambda: iter((*pieces, AudioUnreadable(reason="the stream was cut")))


def music(source: AudioSource, speaker: Speaker, *, fade_in: float = 0.0, fade_out: float = 0.0) -> HoldMusic:
    return HoldMusic(
        source=source, speaker=speaker, rate=RATE, volume=1.0, chunk=0.5, fade_in=fade_in, fade_out=fade_out
    )


def eight_bytes_for(speaker: Speaker) -> HoldMusic:
    return music(Tracks(tracks=[frames(pcm(1, 2), pcm(3, 4))]), speaker)


async def played(hold: HoldMusic, sleeps: int) -> None:
    hold.sleep = Clock(sleeps=sleeps)
    with pytest.raises(StoppedError):
        await hold()


async def test_the_music_starts_one_chunk_ahead() -> None:
    speaker = RecordedSpeaker()
    await played(eight_bytes_for(speaker), sleeps=0)
    assert speaker.played == [pcm(1), pcm(2)]


async def test_the_music_goes_on_one_chunk_per_chunk_of_time() -> None:
    speaker = RecordedSpeaker()
    await played(eight_bytes_for(speaker), sleeps=2)
    assert speaker.played == [pcm(1), pcm(2), pcm(3), pcm(4)]


async def test_the_music_waits_a_chunk_of_time_between_chunks() -> None:
    hold = eight_bytes_for(RecordedSpeaker())
    clock = Clock(sleeps=2)
    hold.sleep = clock
    with pytest.raises(StoppedError):
        await hold()
    assert clock.slept == [0.5, 0.5]


async def test_the_music_waits_while_what_it_played_is_held_back() -> None:
    speaker = RecordedSpeaker(held_back=[5, 5])
    await played(eight_bytes_for(speaker), sleeps=3)
    assert speaker.played == [pcm(1), pcm(2), pcm(3)]


async def test_the_music_held_back_waits_a_chunk_of_time_at_a_time() -> None:
    hold = eight_bytes_for(RecordedSpeaker(held_back=[5, 5]))
    clock = Clock(sleeps=3)
    hold.sleep = clock
    with pytest.raises(StoppedError):
        await hold()
    assert clock.slept == [0.5, 0.5, 0.5]


async def test_the_music_goes_on_once_what_it_played_is_heard() -> None:
    speaker = RecordedSpeaker(held_back=[5, 4])
    await played(eight_bytes_for(speaker), sleeps=3)
    assert speaker.played == [pcm(1), pcm(2), pcm(3), pcm(4)]


async def test_a_live_audio_held_back_drops_what_it_cannot_play() -> None:
    speaker = RecordedSpeaker(held_back=[5])
    source = Tracks(tracks=[frames(pcm(1, 2, 3, 4, 5, 6))], live=True)
    await played(music(source, speaker), sleeps=2)
    assert speaker.played == [pcm(1), pcm(2), pcm(4)]


async def test_the_music_resumes_where_it_stopped() -> None:
    speaker = RecordedSpeaker()
    hold = eight_bytes_for(speaker)
    await played(hold, sleeps=0)
    await played(hold, sleeps=0)
    assert speaker.played == [pcm(1), pcm(2), pcm(3), pcm(4)]


async def test_the_next_track_follows_the_end_of_a_track() -> None:
    speaker = RecordedSpeaker()
    await played(music(Tracks(tracks=[frames(pcm(1)), frames(pcm(2))]), speaker), sleeps=0)
    assert speaker.played == [pcm(1), pcm(2)]


async def test_a_track_is_picked_only_when_the_last_one_ends() -> None:
    source = Tracks(tracks=[frames(pcm(1, 2, 3, 4))])
    await played(music(source, RecordedSpeaker()), sleeps=1)
    assert source.picked == ["track 1"]


async def test_a_source_that_gives_no_audio_leaves_the_hold_silent() -> None:
    speaker = RecordedSpeaker()
    await music(Refusing(), speaker)()
    assert speaker.played == []


async def test_a_track_that_fails_before_any_sound_leaves_the_rest_of_the_hold_silent() -> None:
    speaker = RecordedSpeaker()
    await music(Tracks(tracks=[failing_after()]), speaker)()
    assert speaker.played == []


async def test_a_track_without_sound_leaves_the_rest_of_the_hold_silent() -> None:
    speaker = RecordedSpeaker()
    await music(Tracks(tracks=[frames(b"")]), speaker)()
    assert speaker.played == []


async def test_a_track_cut_after_its_sound_gives_way_to_the_next_one() -> None:
    speaker = RecordedSpeaker()
    await played(music(Tracks(tracks=[failing_after(pcm(1)), frames(pcm(2))]), speaker), sleeps=0)
    assert speaker.played == [pcm(1), pcm(2)]


async def test_a_track_cut_short_is_played_up_to_where_it_was_cut() -> None:
    speaker = RecordedSpeaker()
    await music(Tracks(tracks=[failing_after(pcm(1)), failing_after()]), speaker)()
    assert speaker.played == [pcm(1)]


LOUD = np.full(8, 16384, dtype=np.int16).tobytes()


def loud_for(speaker: Speaker, *, fade_in: float = 0.0, fade_out: float = 0.0) -> HoldMusic:
    hold = music(Tracks(tracks=[frames(LOUD)]), speaker, fade_in=fade_in, fade_out=fade_out)
    hold.chunk = 1.0
    return hold


def samples_of(pcm: bytes) -> list[int]:
    return array("h", pcm).tolist()


async def test_the_music_plays_at_the_volume_set() -> None:
    speaker = RecordedSpeaker()
    hold = loud_for(speaker)
    hold.volume = 0.5
    await played(hold, sleeps=0)
    assert samples_of(speaker.played[0]) == [8192, 8192]


async def test_the_music_fades_in_before_its_first_chunk() -> None:
    speaker = RecordedSpeaker()
    await played(loud_for(speaker, fade_in=2.0), sleeps=0)
    assert samples_of(speaker.played[0]) == [0, 5461, 10922, 16384]


async def test_without_a_fade_in_the_music_starts_whole() -> None:
    speaker = RecordedSpeaker()
    await played(loud_for(speaker), sleeps=0)
    assert samples_of(speaker.played[0]) == [16384, 16384]


async def faded(hold: HoldMusic) -> HoldMusic:
    await played(hold, sleeps=0)
    hold.fade()
    return hold


async def test_fading_out_plays_the_next_of_the_music_down_to_silence() -> None:
    speaker = RecordedSpeaker()
    _ = await faded(loud_for(speaker, fade_out=2.0))
    assert samples_of(speaker.played[-1]) == [16384, 10922, 5461, 0]


async def test_fading_out_first_drops_what_the_music_had_queued() -> None:
    speaker = RecordedSpeaker()
    _ = await faded(loud_for(speaker, fade_out=2.0))
    assert speaker.stops == 1


async def test_without_a_fade_out_stopping_plays_nothing_more() -> None:
    speaker = RecordedSpeaker()
    _ = await faded(loud_for(speaker))
    assert len(speaker.played) == 2


def test_fading_out_before_any_hold_plays_nothing() -> None:
    speaker = RecordedSpeaker()
    loud_for(speaker, fade_out=2.0).fade()
    assert speaker.played == []


async def held_twice(hold: HoldMusic) -> None:
    await played(hold, sleeps=0)
    hold.fade()
    await played(hold, sleeps=0)


async def test_a_live_audio_is_opened_again_at_the_next_hold() -> None:
    source = Tracks(tracks=[frames(pcm(1, 2, 3, 4, 5, 6))], live=True)
    await held_twice(music(source, RecordedSpeaker()))
    assert source.picked == ["track 1", "track 2"]


async def test_a_live_audio_drops_what_was_decoded_ahead_at_the_end_of_a_hold() -> None:
    speaker = RecordedSpeaker()
    await held_twice(music(Tracks(tracks=[frames(pcm(1, 2, 3, 4, 5, 6))], live=True), speaker))
    assert speaker.played == [pcm(1), pcm(2), pcm(1), pcm(2)]


async def test_an_audio_that_is_not_live_is_kept_from_one_hold_to_the_next() -> None:
    source = Tracks(tracks=[frames(pcm(1, 2, 3, 4, 5, 6))])
    await held_twice(music(source, RecordedSpeaker()))
    assert source.picked == ["track 1"]
