import tomllib
from pathlib import Path
from typing import Final

from aican.configuration.reload import (
    Loaded,
    Overridden,
    Reloaded,
    Unreadable,
    hold_music_changed,
    kept_logging,
    kept_voice,
    logging_changed,
    read_settings,
    reloaded,
    voice_changed,
)
from aican.configuration.settings import Settings

MUMBLE: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""

SMART_TURN: Final = """
[end_of_turn]
adapter = "smart_turn"
"""

NO_ECHO_FILTER: Final = """
[echo_filter]
adapter = "none"
"""

NO_TOOL_SOUND: Final = """
[tool_sound]
adapter = "none"
"""

ANOTHER_VOICE: Final = """
[speech_synthesis]
gain = 1.5
[speech_synthesis.openai]
model = "other"
voice = "fr_female"
first_audio_timeout = 9.0
health = "/healthz"
[post_processing]
speed = 1.2
"""

ANOTHER_HOLD_MUSIC: Final = """
[hold_music]
volume = 0.5
fade_in = 2.0
fade_out = 2.0
[hold_music.source]
adapter = "file"
[hold_music.source.file]
path = "/music.mp3"
"""

NO_ENVIRONMENT: dict[str, str] = {}


def file_of(*sections: str) -> dict[str, object]:
    return tomllib.loads("\n".join((*sections, MUMBLE)))


def reload_of(before: dict[str, object], after: dict[str, object], environ: dict[str, str]) -> Reloaded:
    return reloaded(
        running=Loaded(settings=Settings.model_validate(before), file=before),
        loaded=Loaded(settings=Settings.model_validate(after), file=after),
        environ=environ,
    )


def changed(before: str, after: str) -> Reloaded:
    return reload_of(file_of(before), file_of(after), NO_ENVIRONMENT)


def test_a_changed_settle_is_applied() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").settings.end_of_turn.settle == 2.0


def test_the_settings_applied_are_named() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").applied == ("end_of_turn.settle",)


def test_a_changed_whisper_model_is_not_applied() -> None:
    reload = changed("", '[speech_recognition.faster_whisper]\nmodel = "small"')
    assert reload.settings.speech_recognition.faster_whisper.model == "large-v3-turbo"


def test_a_changed_whisper_model_is_named_as_needing_a_restart() -> None:
    reload = changed("", '[speech_recognition.faster_whisper]\nmodel = "small"')
    assert reload.restart == ("speech_recognition.faster_whisper.model",)


def test_a_setting_applied_needs_no_restart() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").restart == ()


def test_an_unchanged_file_applies_nothing() -> None:
    assert changed("", "").applied == ()


def test_the_reloaded_file_becomes_the_running_one() -> None:
    after = file_of("[end_of_turn]\nsettle = 2.0")
    assert reload_of(file_of(), after, NO_ENVIRONMENT).file == after


def test_the_voice_activity_thresholds_and_durations_are_applied() -> None:
    reload = changed(
        "",
        """
        [voice_activity]
        volume_threshold = 400.0
        longest = 20.0
        shortest_voice = 0.2
        preroll = 0.4
        barge_in = 0.6
        barge_window = 1.5
        [voice_activity.silero]
        voice_probability = 0.6
        """,
    )
    assert reload.applied == (
        "voice_activity.barge_in",
        "voice_activity.barge_window",
        "voice_activity.longest",
        "voice_activity.preroll",
        "voice_activity.shortest_voice",
        "voice_activity.silero.voice_probability",
        "voice_activity.volume_threshold",
    )


def test_the_silence_that_ends_a_sentence_is_applied() -> None:
    assert changed("", "[end_of_turn]\nsilence = 1.0").settings.end_of_turn.silence == 1.0


def test_the_timings_and_threshold_of_smart_turn_are_applied() -> None:
    reload = changed(
        SMART_TURN,
        SMART_TURN + "[end_of_turn.smart_turn]\nshort_pause = 0.3\nunfinished_silence = 2.5\nturn_threshold = 0.7",
    )
    assert reload.applied == (
        "end_of_turn.smart_turn.short_pause",
        "end_of_turn.smart_turn.turn_threshold",
        "end_of_turn.smart_turn.unfinished_silence",
    )


def test_the_settle_is_applied_when_the_end_of_turn_changes_adapter() -> None:
    assert changed("", SMART_TURN + "settle = 2.0").applied == ("end_of_turn.settle",)


def test_a_new_end_of_turn_adapter_needs_a_restart() -> None:
    assert "end_of_turn.adapter" in changed("", SMART_TURN).restart


def test_the_silence_waits_for_a_restart_when_the_end_of_turn_changes_adapter() -> None:
    assert "end_of_turn.silence" in changed("", SMART_TURN + "silence = 1.0").restart


def test_the_echo_filter_rules_are_applied() -> None:
    reload = changed("", "[echo_filter]\nwindow = 30.0\nfewest_words = 5\nlikeness = 0.8")
    assert reload.applied == ("echo_filter.fewest_words", "echo_filter.likeness", "echo_filter.window")


def test_a_new_echo_filter_adapter_is_applied_with_its_rules() -> None:
    assert changed(NO_ECHO_FILTER, "[echo_filter]\nlikeness = 0.8").applied == (
        "echo_filter.adapter",
        "echo_filter.fewest_words",
        "echo_filter.likeness",
        "echo_filter.window",
    )


def test_a_new_acknowledgement_adapter_is_applied_with_its_settings() -> None:
    reload = changed("", '[acknowledgement]\nadapter = "claude_code"\n[acknowledgement.claude_code]\nmodel = "sonnet"')
    assert {"acknowledgement.adapter", "acknowledgement.claude_code.model"} <= set(reload.applied)
    assert reload.restart == ()


def test_the_acknowledgement_goes_back_to_the_router() -> None:
    assert changed('[acknowledgement]\nadapter = "claude_code"', "").settings.acknowledgement.adapter == "router"


def test_the_ducking_is_applied() -> None:
    reload = changed("", "[ducking]\nlowered = 0.2\ndrop = 0.2\nfade = 8.0\nquiet = 1.0\nrise = 1.0")
    assert reload.applied == ("ducking.drop", "ducking.fade", "ducking.lowered", "ducking.quiet", "ducking.rise")


def test_the_sound_held_of_the_tools_is_applied() -> None:
    assert changed("", "[tool_sound]\nheld = 0.3").applied == ("tool_sound.held",)


def test_the_sound_held_of_the_tools_is_applied_when_it_changes_adapter() -> None:
    assert changed("", NO_TOOL_SOUND + "held = 0.3").applied == ("tool_sound.held",)


LIVEKIT: Final = """
[input_processing]
adapter = "livekit"
"""


def test_the_alignment_of_the_reference_and_the_delay_livekit_is_told_are_applied() -> None:
    reload = changed(
        LIVEKIT, LIVEKIT + "reference_delay = 0.45\njitter = 0.0\n[input_processing.livekit]\nstream_delay = 0.23"
    )
    assert reload.applied == (
        "input_processing.jitter",
        "input_processing.livekit.stream_delay",
        "input_processing.reference_delay",
    )


def test_the_alignment_of_the_reference_is_applied_when_the_input_processing_changes_adapter() -> None:
    assert changed("", LIVEKIT + "reference_delay = 0.45").applied == ("input_processing.reference_delay",)


def test_how_the_delay_of_the_echo_is_followed_is_applied() -> None:
    reload = changed(LIVEKIT, LIVEKIT + "[input_processing.follow]\nevery = 0.5\nstrength = 0.2")
    assert reload.applied == ("input_processing.follow.every", "input_processing.follow.strength")


def test_how_the_delay_of_the_echo_is_followed_is_applied_when_the_input_processing_changes_adapter() -> None:
    reload = changed("", LIVEKIT + "[input_processing.follow]\nwindow = 1.5")
    assert reload.applied == ("input_processing.follow.window",)


def test_a_new_adapter_following_the_delay_needs_a_restart() -> None:
    reload = changed(LIVEKIT, LIVEKIT + '[input_processing.follow]\nadapter = "none"')
    assert reload.restart == ("input_processing.follow.adapter",)


def test_a_new_input_processing_adapter_needs_a_restart() -> None:
    assert changed("", LIVEKIT).restart == ("input_processing.adapter", "input_processing.livekit.stream_delay")


def test_the_delay_of_the_hold_music_is_applied() -> None:
    assert changed("", "[hold_music]\ndelay = 3.0").applied == ("hold_music.delay",)


def test_the_wait_for_an_assistant_never_heard_from_is_applied() -> None:
    reload = changed("", "[assistant.claude_code]\nunanswered_after = 20.0")
    assert reload.applied == ("assistant.claude_code.unanswered_after",)


def test_the_threshold_of_the_understanding_is_applied() -> None:
    assert changed("", "[understanding]\nthreshold = 0.65").applied == ("understanding.threshold",)


def test_the_compressor_is_applied() -> None:
    reload = changed("", "[post_processing.compressor]\nenabled = true\nratio = 4.0")
    assert reload.applied == ("post_processing.compressor.enabled", "post_processing.compressor.ratio")


def test_the_cache_directory_is_applied() -> None:
    assert changed("", 'cache_directory = "/tmp/cache"').applied == ("cache_directory",)


def test_the_voice_is_applied() -> None:
    reload = changed("", ANOTHER_VOICE)
    assert reload.applied == (
        "post_processing.speed",
        "speech_synthesis.gain",
        "speech_synthesis.openai.first_audio_timeout",
        "speech_synthesis.openai.health",
        "speech_synthesis.openai.model",
        "speech_synthesis.openai.voice",
    )


def test_a_first_audio_timeout_beyond_the_running_timeout_needs_a_restart() -> None:
    reload = changed(
        "[speech_synthesis.openai]\ntimeout = 30.0",
        "[speech_synthesis.openai]\ntimeout = 60.0\nfirst_audio_timeout = 50.0",
    )
    assert reload.restart == ("speech_synthesis.openai.first_audio_timeout", "speech_synthesis.openai.timeout")


def test_the_address_of_the_speech_server_needs_a_restart() -> None:
    reload = changed("", '[speech_synthesis.openai]\nurl = "http://other:8000"\ntimeout = 60.0\nconnect_timeout = 9.0')
    assert reload.restart == (
        "speech_synthesis.openai.connect_timeout",
        "speech_synthesis.openai.timeout",
        "speech_synthesis.openai.url",
    )


def test_the_hold_music_is_applied() -> None:
    reload = changed("", ANOTHER_HOLD_MUSIC)
    assert reload.applied == (
        "hold_music.fade_in",
        "hold_music.fade_out",
        "hold_music.source",
        "hold_music.source.adapter",
        "hold_music.source.file.path",
        "hold_music.volume",
    )


def test_the_volume_of_the_clips_is_applied() -> None:
    assert changed("", "[clips]\nvolume = 0.5").applied == ("clips.volume",)


def test_the_folders_of_the_clips_need_a_restart() -> None:
    assert changed("", '[clips.source.folder]\ndirectories = ["/tmp"]').restart == ("clips.source.folder.directories",)


def test_the_logging_is_applied() -> None:
    reload = changed("", 'log_retention = 3\n[logging.root]\nlevel = "DEBUG"')
    assert reload.applied == ("log_retention", "logging", "logging.root.level")


def test_the_log_file_needs_a_restart() -> None:
    assert changed("", 'log_file = "/tmp/other.log"').restart == ("log_file",)


def test_the_telemetry_files_are_applied() -> None:
    reload = changed("", '[telemetry.opentelemetry]\ndirectory = "/tmp/telemetry"\nretention = 3')
    assert reload.applied == ("telemetry.opentelemetry.directory", "telemetry.opentelemetry.retention")


def test_the_wait_before_a_hang_is_reported_is_applied() -> None:
    assert changed("", "hang_after = 45.0").applied == ("hang_after",)


def test_the_language_needs_a_restart() -> None:
    assert changed("", 'language = "fr"').restart == ("language",)


def moved_server() -> dict[str, object]:
    return tomllib.loads(MUMBLE.replace("voice.example.org", "other.example.org"))


def overridden_by(environ: dict[str, str]) -> tuple[Overridden, ...]:
    return reload_of(file_of(), moved_server(), environ).overridden


def test_a_key_changed_in_the_file_but_set_by_the_environment_is_named_with_its_variable() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__HOST": "env.example.org"}) == (
        Overridden(key="transport.mumble.host", variable="AICAN_TRANSPORT__MUMBLE__HOST"),
    )


def test_a_variable_that_sets_a_whole_section_overrides_its_keys() -> None:
    assert overridden_by({"AICAN_TRANSPORT": "{}"}) == (
        Overridden(key="transport.mumble.host", variable="AICAN_TRANSPORT"),
    )


def test_a_variable_is_recognised_whatever_its_case() -> None:
    assert overridden_by({"aican_transport__mumble__host": "env.example.org"}) == (
        Overridden(key="transport.mumble.host", variable="aican_transport__mumble__host"),
    )


def test_a_variable_of_another_key_overrides_nothing() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__PORT": "1"}) == ()


def test_a_variable_with_a_longer_name_overrides_nothing() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__HOSTNAME": "env.example.org"}) == ()


def test_a_variable_of_another_program_overrides_nothing() -> None:
    assert overridden_by({"TRANSPORT__MUMBLE__HOST": "env.example.org"}) == ()


def test_a_key_set_by_the_environment_and_unchanged_in_the_file_is_not_named() -> None:
    environ = {"AICAN_TRANSPORT__MUMBLE__HOST": "env.example.org"}
    assert reload_of(file_of(), file_of(), environ).overridden == ()


def written(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(text, encoding="utf-8")
    return path


def reason_of(read: Loaded | Unreadable) -> str:
    assert isinstance(read, Unreadable)
    return read.reason


def loaded_from(read: Loaded | Unreadable) -> Loaded:
    assert isinstance(read, Loaded)
    return read


def test_a_valid_file_gives_its_settings(tmp_path: Path) -> None:
    read = read_settings(written(tmp_path, MUMBLE + "[end_of_turn]\nsettle = 2.0"))
    assert loaded_from(read).settings.end_of_turn.settle == 2.0


def test_a_valid_file_gives_its_content(tmp_path: Path) -> None:
    assert loaded_from(read_settings(written(tmp_path, MUMBLE))).file == tomllib.loads(MUMBLE)


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    assert "No such file" in reason_of(read_settings(tmp_path / "config.toml"))


def test_a_file_that_is_not_toml_is_refused(tmp_path: Path) -> None:
    assert "not valid TOML" in reason_of(read_settings(written(tmp_path, MUMBLE + "[end_of_turn\n")))


def test_an_invalid_value_is_refused_with_its_key(tmp_path: Path) -> None:
    text = MUMBLE + "[voice_activity]\nshortest_voice = 0.9\nbarge_in = 0.5"
    assert "voice_activity" in reason_of(read_settings(written(tmp_path, text)))


def test_an_invalid_value_is_refused_without_the_value(tmp_path: Path) -> None:
    text = MUMBLE.replace('password = "secret"', 'password = ["hunter2"]')
    assert "hunter2" not in reason_of(read_settings(written(tmp_path, text)))


def test_an_invalid_value_is_refused_with_the_path_to_it(tmp_path: Path) -> None:
    text = MUMBLE.replace('password = "secret"', 'password = ["hunter2"]')
    assert "transport.mumble.mumble.password" in reason_of(read_settings(written(tmp_path, text)))


def settings_of(*sections: str) -> Settings:
    return Settings.model_validate(file_of(*sections))


def test_another_voice_changes_the_voice() -> None:
    assert voice_changed(settings_of(), settings_of(ANOTHER_VOICE))


def test_another_cache_directory_changes_the_voice() -> None:
    assert voice_changed(settings_of(), settings_of('cache_directory = "/tmp/cache"'))


def test_another_compressor_changes_the_voice() -> None:
    assert voice_changed(settings_of(), settings_of("[post_processing.compressor]\nenabled = true"))


def test_a_free_setting_leaves_the_voice() -> None:
    assert not voice_changed(settings_of(), settings_of("[end_of_turn]\nsettle = 2.0"))


def test_another_hold_music_changes_the_hold_music() -> None:
    assert hold_music_changed(settings_of(), settings_of(ANOTHER_HOLD_MUSIC))


def test_the_delay_of_the_hold_music_leaves_the_hold_music() -> None:
    assert not hold_music_changed(settings_of(), settings_of("[hold_music]\ndelay = 3.0"))


def test_another_retention_changes_the_logging() -> None:
    assert logging_changed(settings_of(), settings_of("log_retention = 3"))


def test_a_logging_section_changes_the_logging() -> None:
    assert logging_changed(settings_of(), settings_of('[logging.root]\nlevel = "DEBUG"'))


def test_a_free_setting_leaves_the_logging() -> None:
    assert not logging_changed(settings_of(), settings_of("[end_of_turn]\nsettle = 2.0"))


def test_a_kept_voice_keeps_the_running_voice() -> None:
    kept = kept_voice(settings_of('cache_directory = "/tmp/cache"', ANOTHER_VOICE), running=settings_of())
    assert not voice_changed(kept, settings_of())


def test_a_kept_voice_keeps_the_other_settings() -> None:
    kept = kept_voice(settings_of(ANOTHER_VOICE, "[end_of_turn]\nsettle = 2.0"), running=settings_of())
    assert kept.end_of_turn.settle == 2.0


def test_a_kept_logging_keeps_the_running_logging() -> None:
    kept = kept_logging(settings_of('log_retention = 3\n[logging.root]\nlevel = "DEBUG"'), running=settings_of())
    assert not logging_changed(kept, settings_of())
