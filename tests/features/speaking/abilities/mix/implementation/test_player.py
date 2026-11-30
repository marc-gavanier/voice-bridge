from array import array
from dataclasses import dataclass, field

import pytest

from voice_bridge.features.speaking.abilities.mix.domain.ducking import DuckingRules
from voice_bridge.features.speaking.abilities.mix.domain.mixing import Layer, empty_mix
from voice_bridge.features.speaking.abilities.mix.domain.played import Pause, Played
from voice_bridge.features.speaking.abilities.mix.domain.ports import Pauses, Reference
from voice_bridge.features.speaking.abilities.mix.implementation.player import Player

FRAME = len(array("h", (0, 0)).tobytes())


def samples(*values: int) -> bytes:
    return array("h", values).tobytes()


@dataclass
class RecordedReference:
    played: list[Played] = field(default_factory=list[Played])

    def __call__(self, played: Played, /) -> None:
        self.played.append(played)


def pulled(player: Player, count: int) -> list[bytes]:
    return [player(FRAME) for _ in range(count)]


def player_heard_by(reference: Reference) -> Player:
    return Player(clock=lambda: 7.5, reference=reference)


def test_the_player_gives_the_transport_what_it_was_asked_to_play() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.VOICE, samples(1, 2))
    assert player(FRAME) == samples(1, 2)


def test_the_player_gives_nothing_while_it_has_no_whole_frame() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.VOICE, samples(1))
    assert player(FRAME) == b""


def test_the_player_mixes_the_layers() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.MUSIC, samples(1, 2))
    player.play(Layer.VOICE, samples(3, 4))
    player.play(Layer.MUSIC, samples(10, 20))
    assert pulled(player, 2) == [samples(4, 6), samples(10, 20)]


def test_stopping_a_layer_drops_it() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.MUSIC, samples(3, 4))
    player.stop(Layer.MUSIC)
    assert player(FRAME) == b""


def test_each_frame_played_is_given_as_the_reference_with_its_time() -> None:
    reference = RecordedReference()
    player = player_heard_by(reference)
    player.play(Layer.VOICE, samples(1, 2))
    _ = player(FRAME)
    assert reference.played == [Played(pcm=samples(1, 2), at=7.5)]


def test_no_reference_is_given_when_nothing_is_played() -> None:
    reference = RecordedReference()
    _ = player_heard_by(reference)(FRAME)
    assert reference.played == []


def test_a_player_without_a_reference_plays_all_the_same() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.VOICE, samples(1, 2))
    assert player(FRAME) == samples(1, 2)


def test_a_channel_plays_on_its_layer() -> None:
    player = Player(clock=lambda: 0.0)
    player.channel(Layer.CLIP).play(samples(1, 2))
    player.channel(Layer.VOICE).play(samples(3, 4))
    assert pulled(player, 2) == [samples(1, 2), samples(3, 4)]


def test_a_channel_stops_its_own_layer_only() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.VOICE, samples(1, 2))
    player.channel(Layer.MUSIC).stop()
    assert player(FRAME) == samples(1, 2)


def test_the_voice_s_channel_stops_the_clip_in_turn_too() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.CLIP, samples(1, 2))
    player.channel(Layer.VOICE).stop()
    assert player(FRAME) == b""


def test_the_first_audio_played_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(clock=lambda: 0.0).play(Layer.VOICE, samples(1))
    assert "playback starts" in caplog.text


def test_audio_added_while_some_is_queued_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = Player(clock=lambda: 0.0)
    player.play(Layer.VOICE, samples(1))
    caplog.clear()
    player.play(Layer.VOICE, samples(2))
    assert caplog.text == ""


def test_stopping_keeps_the_sound_of_the_tools() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.TOOLS, samples(1, 2))
    player.channel(Layer.VOICE).stop()
    assert player(FRAME) == samples(1, 2)


def test_the_speaker_s_voice_lowers_the_tools() -> None:
    player = Player(
        clock=lambda: 0.0,
        mix=empty_mix(ducking=DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2), held=None),
    )
    player.play(Layer.TOOLS, samples(100, 100))
    player.hear(talking=True)
    assert player(FRAME) == samples(100, 75)


def test_the_sound_of_the_tools_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(clock=lambda: 0.0).play(Layer.TOOLS, samples(1))
    assert caplog.text == ""


def test_the_hold_music_is_not_logged_as_playback(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    Player(clock=lambda: 0.0).play(Layer.MUSIC, samples(1))
    assert caplog.text == ""


def test_the_voice_over_the_tools_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = Player(clock=lambda: 0.0)
    player.play(Layer.TOOLS, samples(1))
    player.play(Layer.VOICE, samples(2))
    assert "playback starts" in caplog.text


def test_a_retuned_player_mixes_by_the_new_rules() -> None:
    rules = DuckingRules(lowered=0.2, drop=4, fade=50, quiet=10, rise=8)
    started = DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2)
    player = Player(clock=lambda: 0.0, mix=empty_mix(ducking=started, held=None))
    player.retune(ducking=rules, held=FRAME)
    assert player.mix == empty_mix(ducking=rules, held=FRAME)


def test_a_channel_tells_what_its_layer_still_has_to_play() -> None:
    player = Player(clock=lambda: 0.0)
    player.play(Layer.MUSIC, samples(1, 2, 3))
    _ = player(FRAME)
    assert player.channel(Layer.MUSIC).queued() == len(samples(3))


def test_a_channel_of_a_layer_never_played_has_nothing_to_play() -> None:
    assert Player(clock=lambda: 0.0).channel(Layer.CLIP).queued() == 0


@dataclass
class RecordedPauses:
    told: list[Pause] = field(default_factory=list[Pause])

    def __call__(self, pause: Pause, /) -> None:
        self.told.append(pause)


PAUSING = DuckingRules(lowered=0.5, drop=1, fade=100, quiet=0, rise=1)


def clip_player(pauses: Pauses) -> Player:
    player = Player(clock=lambda: 7.5, pauses=pauses, mix=empty_mix(ducking=PAUSING, held=None))
    player.play(Layer.CLIP, samples(*([100] * 20)))
    return player


def test_the_player_tells_when_what_plays_in_turn_pauses() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 3)
    assert pauses.told == [Pause(paused=True, at=7.5)]


def test_the_player_tells_when_what_plays_in_turn_resumes() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.hear(talking=False)
    _ = pulled(player, 2)
    assert pauses.told == [Pause(paused=True, at=7.5), Pause(paused=False, at=7.5)]


def test_the_player_tells_nothing_while_what_plays_in_turn_goes_on() -> None:
    pauses = RecordedPauses()
    _ = pulled(clip_player(pauses), 3)
    assert pauses.told == []


def test_the_player_tells_a_paused_turn_stopped_as_resumed() -> None:
    pauses = RecordedPauses()
    player = clip_player(pauses)
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.channel(Layer.VOICE).stop()
    _ = pulled(player, 1)
    assert pauses.told == [Pause(paused=True, at=7.5), Pause(paused=False, at=7.5)]


def test_a_player_told_of_no_pause_still_plays() -> None:
    player = Player(clock=lambda: 0.0, mix=empty_mix(ducking=PAUSING, held=None))
    player.play(Layer.CLIP, samples(*([100] * 20)))
    player.hear(talking=True)
    assert pulled(player, 3)[2] == b""


def test_a_pause_of_what_plays_in_turn_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = clip_player(RecordedPauses())
    player.hear(talking=True)
    _ = pulled(player, 2)
    assert "playback paused" in caplog.text


def test_a_resumption_of_what_plays_in_turn_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    player = clip_player(RecordedPauses())
    player.hear(talking=True)
    _ = pulled(player, 2)
    player.hear(talking=False)
    _ = pulled(player, 1)
    assert "playback resumed" in caplog.text
