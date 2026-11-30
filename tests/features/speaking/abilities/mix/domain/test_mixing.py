from array import array

from voice_bridge.features.speaking.abilities.mix.domain.ducking import Ducking, DuckingRules
from voice_bridge.features.speaking.abilities.mix.domain.mixing import (
    Layer,
    Mix,
    empty_mix,
    hear,
    pull,
    queue,
    queued,
    retuned,
    stop,
)


def samples(*values: int) -> bytes:
    return array("h", values).tobytes()


def mix_of(*sounds: tuple[Layer, bytes]) -> Mix:
    mix = empty_mix(ducking=None, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def frames_of(mix: Mix, size: int, count: int) -> list[bytes]:
    frames: list[bytes] = []
    for _ in range(count):
        frame, mix = pull(mix, size)
        frames.append(frame)
    return frames


def test_an_empty_mix_holds_nothing() -> None:
    assert queued(empty_mix(ducking=None, held=None)) == 0


def test_a_sound_queued_is_held_whole() -> None:
    assert queued(mix_of((Layer.VOICE, samples(1, 2, 3)))) == len(samples(1, 2, 3))


def test_a_sound_is_pulled_frame_by_frame() -> None:
    assert frames_of(mix_of((Layer.VOICE, samples(1, 2, 3, 4))), len(samples(1, 2)), 2) == [
        samples(1, 2),
        samples(3, 4),
    ]


def test_nothing_is_pulled_until_a_whole_frame_is_queued() -> None:
    assert pull(mix_of((Layer.VOICE, samples(1))), len(samples(1, 2)))[0] == b""


def test_a_frame_not_pulled_stays_queued() -> None:
    mix = mix_of((Layer.VOICE, samples(1)))
    assert pull(mix, len(samples(1, 2)))[1] == mix


def test_a_sound_added_to_its_layer_follows_it() -> None:
    mix = mix_of((Layer.VOICE, samples(1)), (Layer.VOICE, samples(2)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(1, 2)


def test_a_sound_in_turn_waits_for_the_sounds_in_turn_already_queued() -> None:
    mix = mix_of((Layer.CLIP, samples(1, 2)), (Layer.VOICE, samples(3, 4)))
    assert frames_of(mix, len(samples(1, 2)), 2) == [samples(1, 2), samples(3, 4)]


def test_a_clip_waits_for_the_voice_already_queued() -> None:
    mix = mix_of((Layer.VOICE, samples(1, 2)), (Layer.CLIP, samples(3, 4)))
    assert frames_of(mix, len(samples(1, 2)), 2) == [samples(1, 2), samples(3, 4)]


def test_a_layer_drained_starts_again_after_the_others_in_turn() -> None:
    mix = mix_of((Layer.VOICE, samples(1)), (Layer.CLIP, samples(2, 3)))
    _, played = pull(mix, len(samples(1)))
    again = queue(played, Layer.VOICE, samples(4))
    assert frames_of(again, len(samples(1)), 3) == [samples(2), samples(3), samples(4)]


def test_the_hold_music_plays_at_once_rather_than_after_the_voice_queued() -> None:
    mix = mix_of((Layer.VOICE, samples(1, 2, 3)), (Layer.MUSIC, samples(10, 20)))
    assert frames_of(mix, len(samples(1)), 3) == [samples(11), samples(22), samples(3)]


def test_the_voice_plays_at_once_rather_than_after_the_hold_music_queued() -> None:
    mix = mix_of((Layer.MUSIC, samples(10, 20)), (Layer.VOICE, samples(1, 2)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(11, 22)


def test_a_sum_louder_than_full_scale_is_clipped_at_its_peak() -> None:
    mix = mix_of((Layer.MUSIC, samples(32000)), (Layer.VOICE, samples(1000)))
    assert pull(mix, len(samples(1)))[0] == samples(32767)


def test_a_sum_quieter_than_full_scale_is_clipped_at_its_trough() -> None:
    mix = mix_of((Layer.MUSIC, samples(-32000)), (Layer.VOICE, samples(-1000)))
    assert pull(mix, len(samples(1)))[0] == samples(-32768)


def test_a_layer_queued_after_a_frame_starts_at_the_end_of_what_is_left() -> None:
    mix = mix_of((Layer.CLIP, samples(1, 2, 3)))
    _, played = pull(mix, len(samples(1)))
    assert queued(queue(played, Layer.VOICE, samples(9))) == len(samples(2, 3, 9))


def test_a_sound_added_to_a_layer_partly_played_follows_what_is_left_of_it() -> None:
    _, played = pull(mix_of((Layer.VOICE, samples(1, 2))), len(samples(1)))
    assert frames_of(queue(played, Layer.VOICE, samples(3)), len(samples(1)), 2) == [samples(2), samples(3)]


def test_a_sound_ending_inside_a_frame_is_followed_by_the_next_within_it() -> None:
    mix = mix_of((Layer.VOICE, samples(1)), (Layer.CLIP, samples(10, 20)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(1, 10)


RULES = DuckingRules(lowered=0.5, drop=2, fade=100, quiet=0, rise=2)


def ducked_mix(*sounds: tuple[Layer, bytes]) -> Mix:
    mix = empty_mix(ducking=RULES, held=None)
    for layer, pcm in sounds:
        mix = queue(mix, layer, pcm)
    return mix


def test_the_tools_play_at_once_rather_than_after_the_voice_queued() -> None:
    mix = mix_of((Layer.VOICE, samples(1, 2)), (Layer.TOOLS, samples(10, 20)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(11, 22)


def test_the_voice_plays_at_once_rather_than_after_the_tools_queued() -> None:
    mix = mix_of((Layer.TOOLS, samples(10, 20)), (Layer.VOICE, samples(1, 2)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(11, 22)


def test_the_tools_hold_only_their_latest_sound() -> None:
    mix = queue(
        queue(empty_mix(ducking=None, held=len(samples(1, 2))), Layer.TOOLS, samples(1, 2)), Layer.TOOLS, samples(3)
    )
    assert pull(mix, len(samples(1, 2)))[0] == samples(2, 3)


def test_the_tools_keep_whole_samples_when_their_oldest_sound_is_dropped() -> None:
    mix = queue(empty_mix(ducking=None, held=3), Layer.TOOLS, samples(1, 2, 3))
    assert pull(mix, len(samples(1)))[0] == samples(3)


def test_the_tools_wait_for_a_whole_frame_rather_than_play_a_part_of_one() -> None:
    mix = mix_of((Layer.VOICE, samples(1, 2)), (Layer.TOOLS, samples(10)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(1, 2)


def test_the_tools_keep_a_part_of_a_frame_for_the_next_one() -> None:
    mix = mix_of((Layer.VOICE, samples(1, 2)), (Layer.TOOLS, samples(10)))
    _, played = pull(mix, len(samples(1, 2)))
    assert pull(queue(played, Layer.TOOLS, samples(20)), len(samples(1, 2)))[0] == samples(10, 20)


def test_stopping_the_voice_drops_the_whole_turn() -> None:
    stopped = stop(mix_of((Layer.VOICE, samples(1)), (Layer.CLIP, samples(2))), Layer.VOICE)
    assert queued(stopped) == 0


def test_stopping_the_voice_keeps_the_hold_music() -> None:
    stopped = stop(mix_of((Layer.VOICE, samples(1)), (Layer.MUSIC, samples(2))), Layer.VOICE)
    assert pull(stopped, len(samples(1)))[0] == samples(2)


def test_stopping_the_voice_keeps_the_sound_of_the_tools() -> None:
    stopped = stop(mix_of((Layer.VOICE, samples(1)), (Layer.TOOLS, samples(2))), Layer.VOICE)
    assert pull(stopped, len(samples(1)))[0] == samples(2)


def test_stopping_the_hold_music_keeps_the_voice() -> None:
    stopped = stop(mix_of((Layer.VOICE, samples(1)), (Layer.MUSIC, samples(2))), Layer.MUSIC)
    assert pull(stopped, len(samples(1)))[0] == samples(1)


def test_the_tools_play_unchanged_while_nobody_speaks() -> None:
    mix = ducked_mix((Layer.TOOLS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 100)


def test_the_bridge_s_voice_ramps_the_tools_down() -> None:
    mix = ducked_mix((Layer.VOICE, samples(0, 0)), (Layer.TOOLS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 75)


def test_the_tools_below_silence_ramp_down_towards_it() -> None:
    mix = ducked_mix((Layer.VOICE, samples(0, 0)), (Layer.TOOLS, samples(-100, -100)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(-100, -75)


def test_the_speaker_s_voice_ramps_the_tools_down() -> None:
    mix = hear(ducked_mix((Layer.TOOLS, samples(100, 100))), talking=True)
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 75)


def test_the_tools_go_on_from_the_level_they_reached() -> None:
    mix = ducked_mix((Layer.VOICE, samples(0, 0, 0, 0)), (Layer.TOOLS, samples(100, 100, 100, 100)))
    assert frames_of(mix, len(samples(1, 2)), 2)[1] == samples(50, 50)


def test_the_tools_come_back_up_once_everyone_is_quiet() -> None:
    mix = ducked_mix((Layer.VOICE, samples(0, 0)), (Layer.TOOLS, samples(100, 100, 100, 100)))
    assert frames_of(mix, len(samples(1, 2)), 2)[1] == samples(50, 75)


def test_a_voice_queued_but_not_yet_heard_leaves_the_clip_before_it_unchanged() -> None:
    mix = ducked_mix((Layer.CLIP, samples(100, 100)), (Layer.VOICE, samples(0, 0)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 100)


def test_the_level_moves_on_while_nothing_plays() -> None:
    mix = hear(ducked_mix(), talking=True)
    _, later = pull(mix, len(samples(1, 2)))
    assert pull(queue(hear(later, talking=False), Layer.TOOLS, samples(100, 100)), len(samples(1, 2)))[0] == samples(
        50, 75
    )


def test_the_level_moves_by_the_whole_samples_of_a_frame_only() -> None:
    mix = hear(ducked_mix(), talking=True)
    assert pull(mix, len(samples(1)) + 1)[1].levels[Layer.TOOLS] == Ducking(
        rules=RULES, level=0.75, speaker=True, quiet_for=0
    )


def test_the_level_is_kept_when_the_voice_is_stopped() -> None:
    mix = ducked_mix((Layer.VOICE, samples(0, 0, 0, 0)), (Layer.TOOLS, samples(100, 100, 100, 100)))
    _, played = pull(mix, len(samples(1, 2)))
    assert pull(hear(stop(played, Layer.VOICE), talking=True), len(samples(1, 2)))[0] == samples(50, 50)


def test_hearing_the_speaker_leaves_a_mix_without_ducking_unchanged() -> None:
    mix = mix_of((Layer.TOOLS, samples(1)))
    assert hear(mix, talking=True) == mix


GENTLER = DuckingRules(lowered=0.2, drop=4, fade=50, quiet=10, rise=8)


def heard_mix() -> Mix:
    return hear(ducked_mix((Layer.TOOLS, samples(10, 20, 30, 40))), talking=True)


def ducking_of(mix: Mix) -> Ducking:
    return mix.levels[Layer.TOOLS]


def test_a_retuned_mix_ducks_by_the_new_rules() -> None:
    assert ducking_of(retuned(heard_mix(), ducking=GENTLER, held=8)).rules == GENTLER


def test_a_retuned_mix_keeps_the_level_its_sound_has_reached() -> None:
    mix = pull(heard_mix(), len(samples(1, 2)))[1]
    assert ducking_of(retuned(mix, ducking=GENTLER, held=8)).level == ducking_of(mix).level


def test_a_retuned_mix_holds_the_new_amount_of_the_tools_sound() -> None:
    assert retuned(heard_mix(), ducking=GENTLER, held=8).held == 8


def test_a_retuned_mix_keeps_its_sounds() -> None:
    mix = heard_mix()
    assert retuned(mix, ducking=GENTLER, held=8).layers == mix.layers


def test_a_clip_retuned_still_drops_to_nothing() -> None:
    assert retuned(heard_mix(), ducking=GENTLER, held=8).levels[Layer.CLIP].rules.lowered == 0.0


def test_a_mix_without_ducking_stays_without_when_retuned() -> None:
    assert retuned(mix_of((Layer.VOICE, samples(1))), ducking=GENTLER, held=8).levels == {}


def test_every_layer_below_the_voice_has_a_level() -> None:
    assert set(ducked_mix().levels) == {Layer.CLIP, Layer.TOOLS, Layer.MUSIC}


def test_the_hold_music_goes_down_under_the_tools() -> None:
    mix = ducked_mix((Layer.TOOLS, samples(0, 0)), (Layer.MUSIC, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 75)


def test_the_tools_stay_up_over_the_hold_music() -> None:
    mix = ducked_mix((Layer.MUSIC, samples(0, 0)), (Layer.TOOLS, samples(100, 100)))
    assert pull(mix, len(samples(1, 2)))[0] == samples(100, 100)


def silenced_mix(*sounds: tuple[Layer, bytes]) -> Mix:
    mix = hear(ducked_mix(*sounds), talking=True)
    return frames_of_mix(mix, len(samples(1, 2)), 52)


def frames_of_mix(mix: Mix, size: int, count: int) -> Mix:
    for _ in range(count):
        _, mix = pull(mix, size)
    return mix


def test_a_clip_at_nothing_gives_no_frame() -> None:
    mix = silenced_mix((Layer.CLIP, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == b""


def test_a_clip_at_nothing_keeps_its_place() -> None:
    mix = silenced_mix((Layer.CLIP, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[1].layers == mix.layers


def test_the_tools_at_nothing_go_on_unheard() -> None:
    mix = silenced_mix((Layer.TOOLS, samples(*([100] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == samples(0, 0)


def test_a_voice_after_a_clip_at_nothing_waits_with_it() -> None:
    mix = silenced_mix((Layer.CLIP, samples(*([100] * 200))), (Layer.VOICE, samples(7, 7)))
    assert pull(mix, len(samples(1, 2)))[1].layers[Layer.VOICE] == mix.layers[Layer.VOICE]


def test_the_hold_music_at_nothing_leaves_the_voice_playing() -> None:
    mix = silenced_mix((Layer.MUSIC, samples(*([100] * 200))), (Layer.VOICE, samples(*([7] * 200))))
    assert pull(mix, len(samples(1, 2)))[0] == samples(7, 7)
