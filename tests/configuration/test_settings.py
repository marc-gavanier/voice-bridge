import json
from importlib.resources import files
from pathlib import Path
from typing import Final, cast

import pytest
from platformdirs import user_data_path, user_runtime_path, user_state_path
from pydantic import HttpUrl, JsonValue, ValidationError

from aican.configuration.settings import (
    LANGUAGES,
    AcknowledgementSettings,
    ClaudeCodeAcknowledgementSettings,
    ClaudeCodePhrasingSettings,
    ClaudeCodeSettings,
    CommandSheetsSettings,
    CompletionSheetSettings,
    CompressorSettings,
    DuckingSettings,
    EchoFilterSettings,
    FileSettings,
    FileSourceSettings,
    FilesRecordingSettings,
    FolderSettings,
    FolderSourceSettings,
    InputProcessingSettings,
    LiveKitInputProcessingSettings,
    LiveKitSettings,
    LocalControlSettings,
    McpServerSettings,
    MumbleTransportSettings,
    NoEchoFilterSettings,
    NoInputProcessingSettings,
    NoRecordingSettings,
    NoToolSoundSettings,
    OnnxEncoderSettings,
    OpenAISpeechSettings,
    PipeWireSettings,
    PipeWireToolSoundSettings,
    PostProcessingSettings,
    RapidfuzzEchoFilterSettings,
    RecordingFilesSettings,
    RecordingSettings,
    RouterAcknowledgementSettings,
    Settings,
    SileroSettings,
    SmartTurnEndOfTurnSettings,
    SmartTurnSettings,
    StreamSettings,
    StreamSourceSettings,
    SubsonicSettings,
    SubsonicSourceSettings,
    ToolSettings,
    ToolSoundSettings,
    VoiceActivitySettings,
    default_config_file,
    load_settings,
    settings_schema,
)

MINIMAL = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""

JSON_TRANSPORT = json.dumps(
    {
        "mumble": {
            "host": "env.example.org",
            "password": "p",
            "server_certificate": "/s.pem",
            "speaker_certificate_hash": "a",
        }
    }
)

SMART_TURN = (
    MINIMAL
    + """
[end_of_turn]
adapter = "smart_turn"
"""
)

SILERO_V6 = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "4c00cd14be0ff5b8bd6846a6eec72741aac837f2/src/silero_vad/data/silero_vad.onnx"
)

HOLD_MUSIC_FILE = """
[hold_music.source]
adapter = "file"

[hold_music.source.file]
path = "/music/hold.mp3"
"""

STARTUP_MUSIC_FILE = """
[hold_music.startup_source]
adapter = "file"

[hold_music.startup_source.file]
path = "/music/startup.ogg"
"""

HOLD_MUSIC_FOLDER = """
[hold_music.source]
adapter = "folder"

[hold_music.source.folder]
directories = ["/music"]
"""

HOLD_MUSIC_STREAM = """
[hold_music.source]
adapter = "stream"

[hold_music.source.stream]
url = "https://icecast.example.org/radio.mp3"
"""

HOLD_MUSIC_SUBSONIC = """
[hold_music.source]
adapter = "subsonic"

[hold_music.source.subsonic]
url = "https://navidrome.example.org"
user = "marc"
"""

EXAMPLE = Path(__file__).parents[2] / "config.example.toml"


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL, encoding="utf-8")
    return path


def test_english_is_the_default_language(config_file: Path) -> None:
    assert load_settings(config_file).language == "en"


def test_the_mumble_server_comes_from_the_config_file(config_file: Path) -> None:
    assert load_settings(config_file).transport.mumble.host == "voice.example.org"


def test_the_standard_mumble_port_is_the_default(config_file: Path) -> None:
    assert load_settings(config_file).transport.mumble.port == 64738


def test_the_password_is_hidden_when_printed(config_file: Path) -> None:
    assert "secret" not in repr(load_settings(config_file))


def test_the_password_is_still_readable_on_purpose(config_file: Path) -> None:
    assert load_settings(config_file).transport.mumble.password.get_secret_value() == "secret"


def test_an_environment_variable_overrides_the_config_file(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_LANGUAGE", "fr")
    assert load_settings(config_file).language == "fr"


def test_a_nested_environment_variable_overrides_the_config_file(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__HOST", "other.example.org")
    assert load_settings(config_file).transport.mumble.host == "other.example.org"


def test_an_adapters_secret_is_read_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__PASSWORD", "from-the-environment")
    assert load_settings(config_file).transport.mumble.password.get_secret_value() == "from-the-environment"


def test_mumble_carries_the_voice_by_default(config_file: Path) -> None:
    assert load_settings(config_file).transport.adapter == "mumble"


def test_the_transport_named_in_the_settings_brings_its_adapters_settings(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text('[transport]\nadapter = "mumble"\n' + MINIMAL, encoding="utf-8")
    assert isinstance(load_settings(path).transport, MumbleTransportSettings)


def test_an_unknown_transport_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text('[transport]\nadapter = "discord"\n' + MINIMAL, encoding="utf-8")
    with pytest.raises(ValidationError, match="adapter"):
        _ = load_settings(path)


def test_the_settings_of_an_adapter_not_chosen_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[transport.discord]\ntoken = "secret"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="discord"):
        _ = load_settings(path)


def test_claude_code_is_the_assistant_by_default(config_file: Path) -> None:
    assert load_settings(config_file).assistant.adapter == "claude_code"


def test_no_claude_code_process_is_known_by_default(config_file: Path) -> None:
    assert load_settings(config_file).assistant.claude_code.claude_pid is None


def test_the_launcher_tells_the_claude_code_process(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID", "4242")
    assert load_settings(config_file).assistant.claude_code.claude_pid == 4242


def test_the_stop_flag_belongs_to_claude_code(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[assistant.claude_code]\nstop_flag = "/run/stop"\n', encoding="utf-8")
    assert load_settings(path).assistant.claude_code.stop_flag == Path("/run/stop")


def test_the_activity_socket_belongs_to_claude_code(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[assistant.claude_code]\nactivity_socket = "/run/activity.sock"\n', encoding="utf-8")
    assert load_settings(path).assistant.claude_code.activity_socket == Path("/run/activity.sock")


def test_the_instructions_file_belongs_to_claude_code(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[assistant.claude_code]\ninstructions_file = "/etc/voice.md"\n', encoding="utf-8")
    assert load_settings(path).assistant.claude_code.instructions_file == Path("/etc/voice.md")


def test_an_unknown_key_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + 'mystery = "value"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="mystery"):
        _ = load_settings(path)


def test_a_missing_server_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text("", encoding="utf-8")
    with pytest.raises(ValidationError, match="transport"):
        _ = load_settings(path)


def test_a_missing_config_file_falls_back_to_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "AICAN_TRANSPORT",
        JSON_TRANSPORT,
    )
    assert load_settings(tmp_path / "absent.toml").transport.mumble.host == "env.example.org"


def test_faster_whisper_recognizes_the_speech_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_recognition.adapter == "faster_whisper"


def test_the_speech_recognition_model_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[speech_recognition.faster_whisper]\nmodel = "large-v3"\n', encoding="utf-8")
    assert load_settings(path).speech_recognition.faster_whisper.model == "large-v3"


def test_the_speech_recognition_model_follows_its_latest_revision_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_recognition.faster_whisper.revision is None


def test_the_speech_recognition_model_revision_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[speech_recognition.faster_whisper]\nrevision = "v1"\n', encoding="utf-8")
    assert load_settings(path).speech_recognition.faster_whisper.revision == "v1"


def test_an_openai_compatible_server_synthesizes_the_speech_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.adapter == "openai"


def test_the_voice_defaults_to_the_one_of_the_language(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.openai.voice is None


def test_the_speech_server_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[speech_synthesis.openai]\nurl = "http://speech.example.org:8880"\n', encoding="utf-8"
    )
    assert str(load_settings(path).speech_synthesis.openai.url) == "http://speech.example.org:8880/"


def test_the_gain_is_neutral_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.gain == 1.0


def test_the_speech_keeps_its_natural_speed_by_default(config_file: Path) -> None:
    assert load_settings(config_file).post_processing.speed == 1.0


def test_the_speed_of_the_speech_comes_from_the_config_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[post_processing]\nspeed = 1.2\n", encoding="utf-8")
    assert load_settings(path).post_processing.speed == 1.2


def test_a_speed_below_half_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="speed"):
        _ = PostProcessingSettings(speed=0.49)


def test_a_speed_above_double_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="speed"):
        _ = PostProcessingSettings(speed=2.01)


def test_the_extreme_speeds_are_accepted() -> None:
    assert (PostProcessingSettings(speed=0.5).speed, PostProcessingSettings(speed=2.0).speed) == (0.5, 2.0)


def test_the_voice_is_post_processed_with_ffmpeg_by_default(config_file: Path) -> None:
    assert load_settings(config_file).post_processing.adapter == "ffmpeg"


def test_the_voice_is_not_compressed_by_default(config_file: Path) -> None:
    assert not load_settings(config_file).post_processing.compressor.enabled


def test_the_compressor_starts_from_settings_made_for_speech() -> None:
    assert CompressorSettings() == CompressorSettings(
        enabled=False, threshold=-20.0, ratio=3.0, attack=10.0, release=150.0, makeup=4.0
    )


def test_the_compressor_comes_from_the_config_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[post_processing.compressor]\nenabled = true\nthreshold = -24.0\n", encoding="utf-8")
    compressor = load_settings(path).post_processing.compressor
    assert (compressor.enabled, compressor.threshold) == (True, -24.0)


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("threshold", -60.01),
        ("threshold", 0.01),
        ("ratio", 0.99),
        ("ratio", 20.01),
        ("attack", 0.0),
        ("attack", 2000.01),
        ("release", 0.0),
        ("release", 9000.01),
        ("makeup", -0.01),
        ("makeup", 36.01),
    ],
)
def test_a_compressor_setting_ffmpeg_would_refuse_stops_the_start(setting: str, value: float) -> None:
    with pytest.raises(ValidationError, match=setting):
        _ = CompressorSettings.model_validate({setting: value})


def lowest_compressor() -> CompressorSettings:
    return CompressorSettings(threshold=-60.0, ratio=1.0, attack=0.01, release=0.01, makeup=0.0)


def highest_compressor() -> CompressorSettings:
    return CompressorSettings(threshold=0.0, ratio=20.0, attack=2000.0, release=9000.0, makeup=36.0)


def test_the_extreme_compressor_settings_are_accepted() -> None:
    assert (lowest_compressor().makeup, highest_compressor().makeup) == (0.0, 36.0)


def test_the_former_speed_of_the_speech_synthesis_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[speech_synthesis]\nspeed = 1.2\n", encoding="utf-8")
    with pytest.raises(ValidationError, match=r"speech_synthesis\.speed became speed in \[post_processing\]"):
        _ = load_settings(path)


def test_the_speech_server_gets_five_seconds_to_accept_the_connection_by_default() -> None:
    assert OpenAISpeechSettings().connect_timeout == 5.0


def test_the_speech_server_gets_ten_seconds_to_send_the_first_audio_by_default() -> None:
    assert OpenAISpeechSettings().first_audio_timeout == 10.0


def test_the_timeouts_of_the_speech_server_come_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + "[speech_synthesis.openai]\ntimeout = 30.0\nconnect_timeout = 2.0\nfirst_audio_timeout = 4.0\n",
        encoding="utf-8",
    )
    openai = load_settings(path).speech_synthesis.openai
    assert (openai.timeout, openai.connect_timeout, openai.first_audio_timeout) == (30.0, 2.0, 4.0)


def test_a_timeout_of_zero_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="timeout"):
        _ = OpenAISpeechSettings(timeout=0.0)


def test_a_connect_timeout_of_zero_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="connect_timeout"):
        _ = OpenAISpeechSettings(connect_timeout=0.0)


def test_a_first_audio_timeout_of_zero_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="first_audio_timeout"):
        _ = OpenAISpeechSettings(first_audio_timeout=0.0)


def test_a_connect_timeout_longer_than_the_timeout_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="connect_timeout"):
        _ = OpenAISpeechSettings(timeout=3.0, connect_timeout=3.1, first_audio_timeout=3.0)


def test_a_first_audio_timeout_longer_than_the_timeout_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="first_audio_timeout"):
        _ = OpenAISpeechSettings(timeout=3.0, connect_timeout=3.0, first_audio_timeout=3.1)


def test_timeouts_as_long_as_the_timeout_are_accepted() -> None:
    openai = OpenAISpeechSettings(timeout=3.0, connect_timeout=3.0, first_audio_timeout=3.0)
    assert (openai.connect_timeout, openai.first_audio_timeout) == (3.0, 3.0)


def test_opentelemetry_records_the_telemetry_by_default(config_file: Path) -> None:
    assert load_settings(config_file).telemetry.adapter == "opentelemetry"


def test_an_unknown_telemetry_adapter_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[telemetry]\nadapter = "statsd"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="adapter"):
        _ = load_settings(path)


def test_the_telemetry_is_written_beside_the_log_by_default(config_file: Path) -> None:
    settings = load_settings(config_file)
    assert settings.telemetry.opentelemetry.directory == settings.log_file.parent.parent / "telemetry"


def test_the_log_keeps_thirty_days_by_default(config_file: Path) -> None:
    assert load_settings(config_file).log_retention == 30


def test_the_telemetry_keeps_thirty_days_by_default(config_file: Path) -> None:
    assert load_settings(config_file).telemetry.opentelemetry.retention == 30


def test_keeping_the_telemetry_forever_is_asked_in_words(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[telemetry.opentelemetry]\nretention = "forever"\n', encoding="utf-8")
    assert load_settings(path).telemetry.opentelemetry.retention == "forever"


def test_no_retention_of_zero_days_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text("log_retention = 0\n" + MINIMAL, encoding="utf-8")
    with pytest.raises(ValidationError, match="log_retention"):
        _ = load_settings(path)


def test_a_retention_is_read_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TELEMETRY__OPENTELEMETRY__RETENTION", "90")
    assert load_settings(config_file).telemetry.opentelemetry.retention == 90


def test_the_example_config_file_starts_the_bridge() -> None:
    assert load_settings(EXAMPLE).transport.mumble.host == "voice.example.org"


def test_the_default_config_file_is_named_after_the_bridge() -> None:
    assert default_config_file().parts[-2:] == ("aican", "config.toml")


def test_a_shortest_voice_longer_than_the_barge_in_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="shortest_voice"):
        _ = VoiceActivitySettings(shortest_voice=0.6, barge_in=0.5)


def test_a_shortest_voice_as_long_as_the_barge_in_is_accepted() -> None:
    assert VoiceActivitySettings(shortest_voice=0.5, barge_in=0.5).shortest_voice == 0.5


def test_silero_detects_the_voice_by_default(config_file: Path) -> None:
    assert load_settings(config_file).voice_activity.adapter == "silero"


def test_the_voice_thresholds_come_from_the_voice_activity_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity]\nvolume_threshold = 800.0\n", encoding="utf-8")
    assert load_settings(path).voice_activity.volume_threshold == 800.0


def test_silero_defaults_to_its_model_at_a_pinned_commit_checked_by_its_hash(config_file: Path) -> None:
    assert load_settings(config_file).voice_activity.silero == SileroSettings(
        url=HttpUrl(SILERO_V6),
        hash="sha256:597d30b3ec076608d059477bb14cfeffdf951bf5cae370d38f65d33bbfe82004",
    )


def test_the_silero_model_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[voice_activity.silero]\nurl = "https://models.example.org/vad.onnx"\nhash = "sha256:00"\n',
        encoding="utf-8",
    )
    assert load_settings(path).voice_activity.silero == SileroSettings(
        url=HttpUrl("https://models.example.org/vad.onnx"), hash="sha256:00"
    )


def test_silero_counts_a_sound_as_voice_from_a_probability_of_one_half_by_default(config_file: Path) -> None:
    assert load_settings(config_file).voice_activity.silero.voice_probability == 0.5


def test_the_voice_probability_comes_from_the_silero_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity.silero]\nvoice_probability = 0.7\n", encoding="utf-8")
    assert load_settings(path).voice_activity.silero.voice_probability == 0.7


def test_a_voice_probability_at_the_root_of_the_voice_activity_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity]\nvoice_probability = 0.7\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="voice_probability"):
        _ = load_settings(path)


def test_the_voice_thresholds_stay_in_the_voice_activity_section_beside_silero(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[voice_activity]\nvolume_threshold = 800.0\n[voice_activity.silero]\nhash = "sha256:00"\n',
        encoding="utf-8",
    )
    assert load_settings(path).voice_activity.volume_threshold == 800.0


def test_the_end_of_turn_model_is_off_by_default(config_file: Path) -> None:
    assert load_settings(config_file).end_of_turn.adapter == "silence"


def test_the_silence_ending_a_turn_comes_from_the_end_of_turn_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[end_of_turn]\nsilence = 1.0\n", encoding="utf-8")
    assert load_settings(path).end_of_turn.silence == 1.0


def test_smart_turn_is_chosen_as_the_end_of_turns_adapter(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[end_of_turn]\nadapter = "smart_turn"\n', encoding="utf-8")
    assert load_settings(path).end_of_turn == SmartTurnEndOfTurnSettings()


def test_smart_turns_settings_come_from_its_own_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(SMART_TURN + "[end_of_turn.smart_turn]\nturn_threshold = 0.7\n", encoding="utf-8")
    assert load_settings(path).end_of_turn == SmartTurnEndOfTurnSettings(
        smart_turn=SmartTurnSettings(turn_threshold=0.7)
    )


def test_smart_turn_defaults_to_its_model_at_a_pinned_revision() -> None:
    assert (SmartTurnSettings().model, SmartTurnSettings().file, SmartTurnSettings().revision) == (
        "pipecat-ai/smart-turn-v3",
        "smart-turn-v3.2-cpu.onnx",
        "f766f81d3cfdf7737ac64aad813d91bbfd56bf93",
    )


def test_the_smart_turn_model_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        SMART_TURN + '[end_of_turn.smart_turn]\nmodel = "example/turn"\nfile = "turn.onnx"\nrevision = "main"\n',
        encoding="utf-8",
    )
    assert load_settings(path).end_of_turn == SmartTurnEndOfTurnSettings(
        smart_turn=SmartTurnSettings(model="example/turn", file="turn.onnx", revision="main")
    )


def test_smart_turns_settings_without_smart_turn_chosen_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[end_of_turn.smart_turn]\nturn_threshold = 0.7\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="smart_turn"):
        _ = load_settings(path)


def test_an_unknown_end_of_turn_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[end_of_turn]\nadapter = "vad"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="vad"):
        _ = load_settings(path)


def test_smart_turn_is_chosen_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_END_OF_TURN__ADAPTER", "smart_turn")
    assert load_settings(config_file).end_of_turn.adapter == "smart_turn"


def test_a_short_pause_as_long_as_the_silence_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="short_pause"):
        _ = SmartTurnEndOfTurnSettings(smart_turn=SmartTurnSettings(short_pause=0.8), silence=0.8)


def test_a_short_pause_shorter_than_the_silence_is_accepted() -> None:
    settings = SmartTurnEndOfTurnSettings(smart_turn=SmartTurnSettings(short_pause=0.3), silence=0.8)
    assert settings.smart_turn.short_pause == 0.3


def test_an_unfinished_silence_no_longer_than_the_silence_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="unfinished_silence"):
        _ = SmartTurnEndOfTurnSettings(smart_turn=SmartTurnSettings(unfinished_silence=0.8), silence=0.8)


def test_smart_turns_bounds_are_checked_against_the_silence_of_the_config_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(SMART_TURN + "silence = 0.1\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="short_pause"):
        _ = load_settings(path)


def test_no_hold_music_plays_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hold_music.source is None


def test_no_startup_music_plays_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hold_music.startup_source is None


def test_the_startup_music_comes_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + STARTUP_MUSIC_FILE, encoding="utf-8")
    assert load_settings(path).hold_music.startup_source == FileSourceSettings(
        file=FileSettings(path=Path("/music/startup.ogg"))
    )


def test_the_hold_music_comes_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FILE, encoding="utf-8")
    assert load_settings(path).hold_music.source == FileSourceSettings(file=FileSettings(path=Path("/music/hold.mp3")))


def test_the_hold_music_comes_from_a_folder(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FOLDER, encoding="utf-8")
    assert load_settings(path).hold_music.source == FolderSourceSettings(
        folder=FolderSettings(directories=(Path("/music"),))
    )


def test_the_hold_music_comes_from_a_stream(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_STREAM, encoding="utf-8")
    assert load_settings(path).hold_music.source == StreamSourceSettings(
        stream=StreamSettings(url=HttpUrl("https://icecast.example.org/radio.mp3"))
    )


def test_a_stream_gives_up_after_ten_seconds_by_default() -> None:
    assert StreamSettings(url=HttpUrl("https://icecast.example.org/radio.mp3")).timeout == 10.0


def test_a_stream_that_is_not_http_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_STREAM.replace("https://", "ftp://"), encoding="utf-8")
    with pytest.raises(ValidationError, match="URL scheme"):
        _ = load_settings(path)


def subsonic_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SubsonicSettings:
    monkeypatch.setenv("AICAN_HOLD_MUSIC__SOURCE__SUBSONIC__PASSWORD", "sesame")
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_SUBSONIC, encoding="utf-8")
    match load_settings(path).hold_music.source:
        case SubsonicSourceSettings(subsonic=subsonic):
            return subsonic
        case other:
            pytest.fail(f"the source is {other!r}")


def test_the_hold_music_comes_from_a_subsonic_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert subsonic_source(tmp_path, monkeypatch).url == HttpUrl("https://navidrome.example.org")


def test_the_subsonic_password_is_read_from_the_environment_beside_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert subsonic_source(tmp_path, monkeypatch).password.get_secret_value() == "sesame"


def test_the_subsonic_password_is_never_shown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "sesame" not in repr(subsonic_source(tmp_path, monkeypatch))


def test_a_subsonic_server_without_a_password_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_SUBSONIC, encoding="utf-8")
    with pytest.raises(ValidationError, match="password"):
        _ = load_settings(path)


def test_random_songs_come_by_batches_of_fifty_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert subsonic_source(tmp_path, monkeypatch).batch == 50


def test_a_batch_of_more_than_the_five_hundred_songs_subsonic_allows_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="batch"):
        _ = SubsonicSettings.model_validate(
            {"url": "https://navidrome.example.org", "user": "marc", "password": "sesame", "batch": 501}
        )


def test_the_hold_musics_file_path_is_read_from_the_environment(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_HOLD_MUSIC__SOURCE", '{"adapter": "file", "file": {"path": "/music/env.mp3"}}')
    assert load_settings(config_file).hold_music.source == FileSourceSettings(
        file=FileSettings(path=Path("/music/env.mp3"))
    )


def test_a_hold_music_source_without_its_adapter_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[hold_music.source.file]\npath = "/music/hold.mp3"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="adapter"):
        _ = load_settings(path)


def test_a_folders_settings_beside_a_file_source_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + HOLD_MUSIC_FILE + '[hold_music.source.folder]\ndirectories = ["/music"]\n', encoding="utf-8"
    )
    with pytest.raises(ValidationError, match="folder"):
        _ = load_settings(path)


def test_clips_are_played_from_the_state_directory_by_default(config_file: Path) -> None:
    assert load_settings(config_file).clips.source.folder.directories == (user_state_path("aican") / "clips",)


def test_the_clips_directories_come_from_the_folders_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[clips.source.folder]\ndirectories = ["/srv/clips", "/srv/music"]\n', encoding="utf-8"
    )
    assert load_settings(path).clips.source.folder.directories == (Path("/srv/clips"), Path("/srv/music"))


def test_a_clips_directory_under_the_home_directory_is_made_absolute(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[clips.source.folder]\ndirectories = ["~/Music", "~"]\n', encoding="utf-8")
    assert load_settings(path).clips.source.folder.directories == (Path.home() / "Music", Path.home())


def test_a_folder_needs_at_least_one_directory() -> None:
    with pytest.raises(ValidationError, match="directories"):
        _ = FolderSettings(directories=())


def test_clips_are_read_from_a_folder_only(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[clips.source]\nadapter = "file"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="folder"):
        _ = load_settings(path)


def test_the_former_clips_directory_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[clips]\ndirectory = "/srv/clips"\n', encoding="utf-8")
    with pytest.raises(ValidationError, match=r"clips\.directory became directories in \[clips\.source\.folder\]"):
        _ = load_settings(path)


def test_a_clip_plays_at_its_own_volume_by_default(config_file: Path) -> None:
    assert load_settings(config_file).clips.volume == 1.0


def test_the_former_clip_limits_say_that_a_clip_is_streamed(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[clips]\nlongest = 300.0\nlargest = 50000000\n", encoding="utf-8")
    with pytest.raises(ValidationError, match=r"largest is gone: .*; clips\.longest is gone: a clip is streamed"):
        _ = load_settings(path)


def test_the_speech_engine_is_checked_on_its_health_route_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.openai.health == "/health"


def test_no_logging_section_is_set_by_default(config_file: Path) -> None:
    assert load_settings(config_file).logging is None


def test_the_logging_section_comes_from_the_config_file(config_file: Path) -> None:
    _ = config_file.write_text(f'{MINIMAL}\n[logging.loggers.httpx]\nlevel = "WARNING"\n', encoding="utf-8")
    assert load_settings(config_file).logging == {"loggers": {"httpx": {"level": "WARNING"}}}


def test_a_hang_is_reported_after_thirty_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hang_after == 30.0


def test_a_hang_delay_must_be_positive(config_file: Path) -> None:
    _ = config_file.write_text(f"hang_after = 0\n{MINIMAL}", encoding="utf-8")
    with pytest.raises(ValidationError, match="hang_after"):
        _ = load_settings(config_file)


def language_files() -> list[str]:
    folder = files("aican.configuration") / "languages"
    return sorted(Path(entry.name).stem for entry in folder.iterdir() if entry.name.endswith(".toml"))


def test_every_language_shipped_can_be_chosen_for_the_hooks() -> None:
    assert language_files() == list(LANGUAGES)


def test_claude_code_chooses_its_own_models_by_default(config_file: Path) -> None:
    claude_code = load_settings(config_file).assistant.claude_code
    assert (claude_code.model, claude_code.subagent_model) == (None, None)


def test_the_models_of_claude_code_come_from_the_config_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[assistant.claude_code]\nmodel = "sonnet"\nsubagent_model = "claude-opus-5-5"\n', encoding="utf-8"
    )
    claude_code = load_settings(path).assistant.claude_code
    assert (claude_code.model, claude_code.subagent_model) == ("sonnet", "claude-opus-5-5")


def test_claude_code_is_said_not_to_answer_after_ten_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).assistant.claude_code.unanswered_after == 10.0


def test_the_wait_for_claude_code_to_answer_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="unanswered_after"):
        _ = ClaudeCodeSettings(unanswered_after=0)


def test_a_model_with_a_longer_context_is_accepted() -> None:
    assert ClaudeCodeSettings(model="opus[1m]").model == "opus[1m]"


def test_an_empty_model_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="model"):
        _ = ClaudeCodeSettings(model="")


def test_a_model_that_could_be_read_as_an_option_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="subagent_model"):
        _ = ClaudeCodeSettings(subagent_model="--dangerously-skip-permissions")


def test_an_onnx_encoder_routes_the_acknowledgements_by_default(config_file: Path) -> None:
    assert load_settings(config_file).understanding.adapter == "onnx"


def test_the_routing_model_defaults_to_multilingual_minilm_at_a_pinned_revision(config_file: Path) -> None:
    assert load_settings(config_file).understanding.onnx == OnnxEncoderSettings(
        model="Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        revision="faf4aa4225822f3bc6376869cb1164e8e3feedd0",
    )


def test_the_routing_model_defaults_to_minilms_optimized_model_and_its_tokenizer() -> None:
    assert (OnnxEncoderSettings().file, OnnxEncoderSettings().tokenizer) == ("model_optimized.onnx", "tokenizer.json")


def test_the_routing_models_files_come_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[understanding.onnx]\nfile = "model.onnx"\ntokenizer = "vocabulary.json"\n', encoding="utf-8"
    )
    assert load_settings(path).understanding.onnx == OnnxEncoderSettings(file="model.onnx", tokenizer="vocabulary.json")


def test_the_routing_model_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[understanding.onnx]\nmodel = "example/encoder-onnx"\nrevision = "main"\n', encoding="utf-8"
    )
    assert load_settings(path).understanding.onnx == OnnxEncoderSettings(model="example/encoder-onnx", revision="main")


def test_the_routing_threshold_stays_in_the_understanding_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[understanding]\nthreshold = 0.65\n", encoding="utf-8")
    assert load_settings(path).understanding.threshold == 0.65


def acknowledgement_of(tmp_path: Path, sections: str) -> AcknowledgementSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[acknowledgement]\n" + sections, encoding="utf-8")
    return load_settings(path).acknowledgement


def test_the_router_says_the_acknowledgements_by_default(config_file: Path) -> None:
    assert load_settings(config_file).acknowledgement == RouterAcknowledgementSettings()


def test_claude_code_writes_the_acknowledgements_when_chosen(tmp_path: Path) -> None:
    assert acknowledgement_of(tmp_path, 'adapter = "claude_code"\n') == ClaudeCodeAcknowledgementSettings()


def test_claude_code_writes_the_acknowledgements_with_haiku_by_default() -> None:
    assert (ClaudeCodePhrasingSettings().model, ClaudeCodePhrasingSettings().effort) == ("haiku", "low")


def test_the_words_of_a_stop_or_an_end_keep_the_routers_acknowledgement_by_default() -> None:
    assert ClaudeCodeAcknowledgementSettings().routed == ("stop", "end")


def test_the_settings_of_claude_codes_acknowledgements_come_from_its_sections(tmp_path: Path) -> None:
    sections = 'adapter = "claude_code"\nwait = 0.4\n[acknowledgement.claude_code]\nmodel = "claude-haiku-5-5"\n'
    assert acknowledgement_of(tmp_path, sections) == ClaudeCodeAcknowledgementSettings(
        wait=0.4, claude_code=ClaudeCodePhrasingSettings(model="claude-haiku-5-5")
    )


def test_claude_codes_settings_with_the_router_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="wait"):
        _ = acknowledgement_of(tmp_path, 'adapter = "router"\nwait = 0.4\n')


def test_an_acknowledgement_model_read_as_an_option_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="model"):
        _ = ClaudeCodePhrasingSettings(model="--dangerously-skip-permissions")


def test_the_removed_word_limit_of_the_acknowledgement_says_it_is_gone(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match=r"acknowledgement\.most_words is gone: a written sentence"):
        _ = acknowledgement_of(tmp_path, 'adapter = "claude_code"\nmost_words = 6\n')


def test_an_unknown_acknowledgement_adapter_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ollama"):
        _ = acknowledgement_of(tmp_path, 'adapter = "ollama"\n')


def echo_filter_of(tmp_path: Path, section: str) -> EchoFilterSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[echo_filter]\n" + section, encoding="utf-8")
    return load_settings(path).echo_filter


def test_the_bridge_drops_its_own_words_heard_back_by_default(config_file: Path) -> None:
    assert load_settings(config_file).echo_filter == RapidfuzzEchoFilterSettings()


def test_the_echo_filter_keeps_sentences_twenty_seconds_by_default() -> None:
    assert RapidfuzzEchoFilterSettings().window == 20.0


def test_the_echo_filter_compares_four_words_or_more_as_a_fragment_by_default() -> None:
    assert RapidfuzzEchoFilterSettings().fewest_words == 4


def test_the_echo_filter_takes_words_three_quarters_alike_for_an_echo_by_default() -> None:
    assert RapidfuzzEchoFilterSettings().likeness == 0.75


def test_the_echo_filter_is_turned_off_in_its_section(tmp_path: Path) -> None:
    assert echo_filter_of(tmp_path, 'adapter = "none"\n') == NoEchoFilterSettings()


def test_the_echo_filters_rules_come_from_its_section(tmp_path: Path) -> None:
    assert echo_filter_of(tmp_path, "window = 10.0\nfewest_words = 3\nlikeness = 0.9\n") == (
        RapidfuzzEchoFilterSettings(window=10.0, fewest_words=3, likeness=0.9)
    )


def test_the_echo_filters_rules_with_the_filter_off_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="window"):
        _ = echo_filter_of(tmp_path, 'adapter = "none"\nwindow = 10.0\n')


def test_an_unknown_echo_filter_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="webrtc"):
        _ = echo_filter_of(tmp_path, 'adapter = "webrtc"\n')


def test_a_likeness_above_one_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="likeness"):
        _ = RapidfuzzEchoFilterSettings(likeness=1.1)


def test_a_likeness_of_zero_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="likeness"):
        _ = RapidfuzzEchoFilterSettings(likeness=0.0)


def test_a_likeness_of_one_is_accepted() -> None:
    assert RapidfuzzEchoFilterSettings(likeness=1.0).likeness == 1.0


def test_the_echo_filter_is_turned_off_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_ECHO_FILTER__ADAPTER", "none")
    assert load_settings(config_file).echo_filter == NoEchoFilterSettings()


def tool_sound_of(tmp_path: Path, section: str) -> ToolSoundSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[tool_sound]\n" + section, encoding="utf-8")
    return load_settings(path).tool_sound


def test_pipewire_brings_the_tools_sound_back_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tool_sound == PipeWireToolSoundSettings()


def test_the_bridge_creates_its_own_output_by_default() -> None:
    assert PipeWireSettings().target is None


def test_the_output_the_bridge_creates_is_named_after_it() -> None:
    assert PipeWireSettings().sink == "aican"


def test_an_existing_output_is_designated_in_the_adapters_section(tmp_path: Path) -> None:
    section = 'adapter = "pipewire"\n[tool_sound.pipewire]\ntarget = "alsa_output.usb"\n'
    assert tool_sound_of(tmp_path, section) == PipeWireToolSoundSettings(
        pipewire=PipeWireSettings(target="alsa_output.usb")
    )


def test_the_tools_sound_can_be_left_out(tmp_path: Path) -> None:
    assert tool_sound_of(tmp_path, 'adapter = "none"\n') == NoToolSoundSettings()


def test_every_sound_below_the_voice_fades_to_nothing_in_five_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).ducking.fade == 5.0


def test_every_sound_below_the_voice_comes_back_after_half_a_second_of_quiet_by_default(config_file: Path) -> None:
    assert load_settings(config_file).ducking.quiet == 0.5


def test_the_ducking_is_set_in_its_own_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[ducking]\nlowered = 0.5\n", encoding="utf-8")
    assert load_settings(path).ducking.lowered == 0.5


def test_a_lowered_level_of_one_is_refused() -> None:
    with pytest.raises(ValidationError, match="lowered"):
        _ = DuckingSettings(lowered=1.0)


@pytest.mark.parametrize("key", ["lowered", "drop", "fade", "quiet", "rise"])
def test_a_former_ducking_key_of_the_tools_sound_says_what_replaced_it(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValidationError, match=rf"tool_sound\.{key} moved to ducking\.{key}"):
        _ = tool_sound_of(tmp_path, f'adapter = "none"\n{key} = 0.5\n')


def test_a_lowered_level_above_full_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = DuckingSettings(lowered=1.5)


def test_a_drop_of_no_time_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = DuckingSettings(drop=0.0)


def test_an_empty_name_for_the_output_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings(sink="")


def with_tools(tmp_path: Path, extra: str) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + extra, encoding="utf-8")
    return path


VLC_AND_CHRONO = """
[[tools]]
alias = "VLC"
dbus = "org.mpris.MediaPlayer2.vlc"

[[tools]]
alias = "chrono"
command = "stopwatchctl"
mcp = { command = "stopwatchctl", args = ["mcp"] }
"""


def test_no_tool_is_declared_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tools == ()


def test_each_tool_is_declared_with_its_alias_and_how_to_reach_it(tmp_path: Path) -> None:
    assert load_settings(with_tools(tmp_path, VLC_AND_CHRONO)).tools == (
        ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc"),
        ToolSettings(
            alias="chrono", command="stopwatchctl", mcp=McpServerSettings(command="stopwatchctl", args=("mcp",))
        ),
    )


def test_a_tool_with_no_way_to_reach_it_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' needs a command, an mcp server or a dbus name"):
        _ = ToolSettings(alias="VLC")


@pytest.mark.parametrize("alias", ["", "../VLC", "VLC/stop", ".hidden", " VLC"])
def test_an_alias_that_is_not_a_spoken_name_is_refused(alias: str) -> None:
    with pytest.raises(ValidationError, match="alias"):
        _ = ToolSettings(alias=alias, command="vlc")


@pytest.mark.parametrize("alias", ["VLC", "timer", "chrono-2", "music player", "café"])
def test_a_spoken_name_is_an_alias(alias: str) -> None:
    assert ToolSettings(alias=alias, command="vlc").alias == alias


def test_an_alias_longer_than_64_characters_is_refused() -> None:
    with pytest.raises(ValidationError, match="alias"):
        _ = ToolSettings(alias="a" * 65, command="vlc")


@pytest.mark.parametrize("name", ["vlc", "org..vlc", ".org.vlc", "org.vlc.", "org.2vlc"])
def test_a_d_bus_name_that_is_not_a_well_known_name_is_refused(name: str) -> None:
    with pytest.raises(ValidationError, match="dbus"):
        _ = ToolSettings(alias="VLC", dbus=name)


MPRIS: Final = "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.xml"
DESCRIBED_VLC = f"""
[[tools]]
alias = "VLC"
dbus = "org.mpris.MediaPlayer2.vlc"
dbus_path = "/org/mpris/MediaPlayer2"
dbus_description = ["{MPRIS}", "~/mpris/org.mpris.MediaPlayer2.Player.xml"]
desktop = "vlc"
"""


def test_a_d_bus_tool_may_link_its_descriptions_and_name_its_desktop_entry(tmp_path: Path) -> None:
    assert load_settings(with_tools(tmp_path, DESCRIBED_VLC)).tools == (
        ToolSettings(
            alias="VLC",
            dbus="org.mpris.MediaPlayer2.vlc",
            dbus_path="/org/mpris/MediaPlayer2",
            dbus_description=(MPRIS, "~/mpris/org.mpris.MediaPlayer2.Player.xml"),
            desktop="vlc",
        ),
    )


@pytest.mark.parametrize("link", ["http://example.org/spec.xml", "spec.xml", "ftp://example.org/spec.xml", ""])
def test_a_description_neither_secure_nor_absolute_is_refused(link: str) -> None:
    with pytest.raises(ValidationError, match="dbus_description"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", dbus_path="/", dbus_description=(link,))


def test_a_description_without_the_path_of_its_object_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' links a dbus_description without its dbus_path"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", dbus_description=(MPRIS,))


def test_a_description_without_a_d_bus_name_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' links a dbus_description without a dbus name"):
        _ = ToolSettings(alias="VLC", command="vlc", dbus_path="/", dbus_description=(MPRIS,))


def test_an_object_path_without_a_description_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' gives a dbus_path without a dbus_description"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", dbus_path="/org/mpris/MediaPlayer2")


@pytest.mark.parametrize("path", ["org/mpris", "/org/", "/org//mpris", "/org/mpris.MediaPlayer2", ""])
def test_an_object_path_d_bus_refuses_is_refused(path: str) -> None:
    with pytest.raises(ValidationError, match="dbus_path"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", dbus_path=path, dbus_description=(MPRIS,))


def test_a_desktop_entry_without_a_d_bus_name_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' names a desktop entry without a dbus name"):
        _ = ToolSettings(alias="VLC", command="vlc", desktop="vlc")


@pytest.mark.parametrize("desktop", ["", "../vlc", "apps/vlc", ".vlc", "vlc.desktop"])
def test_a_desktop_entry_that_is_not_a_desktop_file_id_is_refused(desktop: str) -> None:
    with pytest.raises(ValidationError, match="desktop"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", desktop=desktop)


LAUNCHED_VLC = """
[[tools]]
alias = "VLC"
dbus = "org.mpris.MediaPlayer2.vlc"
launch = ["cvlc", "--control", "dbus"]
"""


def test_a_d_bus_tool_may_declare_the_command_it_is_launched_with(tmp_path: Path) -> None:
    assert load_settings(with_tools(tmp_path, LAUNCHED_VLC)).tools[0].launch == ("cvlc", "--control", "dbus")


def test_a_tool_has_no_launch_command_by_default() -> None:
    assert ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc").launch == ()


def test_a_launch_command_without_a_d_bus_name_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' declares a launch command without a dbus name"):
        _ = ToolSettings(alias="VLC", command="vlc", launch=("cvlc",))


def test_a_launch_command_beside_a_desktop_entry_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' is launched either by its desktop entry or by its launch"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", desktop="vlc", launch=("cvlc",))


def test_a_launch_command_with_an_empty_program_is_refused() -> None:
    with pytest.raises(ValidationError, match="launch"):
        _ = ToolSettings(alias="VLC", dbus="org.mpris.MediaPlayer2.vlc", launch=("", "--control", "dbus"))


def test_two_tools_with_the_same_alias_whatever_its_case_are_refused(tmp_path: Path) -> None:
    twice = '[[tools]]\nalias = "VLC"\ncommand = "vlc"\n[[tools]]\nalias = "vlc"\ncommand = "cvlc"\n'
    with pytest.raises(ValidationError, match="two tools share an alias"):
        _ = load_settings(with_tools(tmp_path, twice))


def test_command_sheets_are_kept_in_the_user_data_directory_by_default() -> None:
    assert CommandSheetsSettings().directory == user_data_path("aican") / "sheets"


def test_the_sources_of_a_sheet_are_tried_in_their_default_order() -> None:
    assert CommandSheetsSettings().sources == ("mcp", "dbus", "cobra", "argcomplete")


def test_a_source_listed_twice_is_refused() -> None:
    with pytest.raises(ValidationError, match="lists a source twice"):
        _ = CommandSheetsSettings(sources=("cobra", "cobra"))


def test_an_unknown_source_is_refused() -> None:
    with pytest.raises(ValidationError, match="sources"):
        _ = CommandSheetsSettings.model_validate({"sources": ["help"]})


@pytest.mark.parametrize("depth", [0, 4])
def test_a_completion_depth_outside_one_to_three_is_refused(depth: int) -> None:
    with pytest.raises(ValidationError, match="depth"):
        _ = CompletionSheetSettings(depth=depth)


def test_the_example_declares_tools_that_load() -> None:
    assert load_settings(EXAMPLE).tools


def test_the_directory_of_the_sheets_may_start_from_the_home() -> None:
    assert CommandSheetsSettings.model_validate({"directory": "~/sheets"}).directory == Path.home() / "sheets"


def _properties(schema: dict[str, JsonValue]) -> list[tuple[str, dict[str, JsonValue]]]:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema.get("$defs", {}))
    objects = [("Settings", schema), *definitions.items()]
    return [
        (f"{name}.{key}", cast("dict[str, JsonValue]", value))
        for name, definition in objects
        for key, value in cast("dict[str, JsonValue]", definition.get("properties", {})).items()
    ]


def test_every_setting_is_described_in_the_schema_its_documentation_is_generated_from() -> None:
    undescribed = [name for name, value in _properties(Settings.model_json_schema()) if "description" not in value]
    assert undescribed == []


def _machine_paths_in(text: str) -> list[str]:
    return [str(path) for path in (Path.home(), user_runtime_path()) if str(path) in text]


def test_the_schema_gives_no_default_path_of_the_machine_it_is_generated_on() -> None:
    assert _machine_paths_in(json.dumps(Settings.model_json_schema())) == []


def _titles(value: JsonValue) -> list[str]:
    match value:
        case dict():
            own = [str(value["title"])] if "title" in value else []
            return own + [title for item in value.values() for title in _titles(item)]
        case list():
            return [title for item in value for title in _titles(item)]
        case _:
            return []


def test_the_schema_titles_only_the_settings_so_that_each_description_shows() -> None:
    assert _titles(settings_schema()) == ["aican settings"]


def recording_of(tmp_path: Path, section: str) -> RecordingSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[recording]\n" + section, encoding="utf-8")
    return load_settings(path).recording


def test_nothing_is_recorded_by_default(config_file: Path) -> None:
    assert load_settings(config_file).recording == NoRecordingSettings()


def test_the_recordings_keep_seven_days_by_default() -> None:
    assert FilesRecordingSettings().retention == 7


def test_the_recordings_are_kept_beside_the_telemetry_by_default() -> None:
    assert RecordingFilesSettings().directory == user_state_path("aican") / "recordings"


def test_the_files_keep_what_the_bridge_hears_by_default() -> None:
    assert RecordingFilesSettings().heard


def test_the_files_keep_what_the_bridge_plays_by_default() -> None:
    assert RecordingFilesSettings().played


def test_the_recording_in_files_is_turned_on_by_its_adapter(tmp_path: Path) -> None:
    assert recording_of(tmp_path, 'adapter = "files"\n') == FilesRecordingSettings()


def test_the_directory_of_the_recordings_may_start_from_the_home_directory(tmp_path: Path) -> None:
    section = 'adapter = "files"\n[recording.files]\ndirectory = "~/recordings"\n'
    assert recording_of(tmp_path, section) == FilesRecordingSettings(
        files=RecordingFilesSettings(directory=Path.home() / "recordings")
    )


def test_the_files_may_leave_out_what_the_bridge_plays(tmp_path: Path) -> None:
    section = 'adapter = "files"\n[recording.files]\nplayed = false\n'
    assert recording_of(tmp_path, section) == FilesRecordingSettings(files=RecordingFilesSettings(played=False))


def test_keeping_the_recordings_forever_is_asked_in_words(tmp_path: Path) -> None:
    assert recording_of(tmp_path, 'adapter = "files"\nretention = "forever"\n').retention == "forever"


def test_the_files_settings_without_their_adapter_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="files"):
        _ = recording_of(tmp_path, "[recording.files]\nheard = false\n")


def test_the_recording_is_turned_on_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_RECORDING__ADAPTER", "files")
    assert load_settings(config_file).recording == FilesRecordingSettings()


def test_a_take_ends_after_a_second_and_a_half_of_silence_by_default() -> None:
    assert NoRecordingSettings().silence == 1.5


def test_a_take_lasts_five_minutes_at_most_by_default() -> None:
    assert NoRecordingSettings().longest == 300.0


def test_the_recording_checks_for_the_end_of_a_take_twice_a_second_by_default() -> None:
    assert NoRecordingSettings().patience == 0.5


def test_a_sound_late_by_sixty_milliseconds_or_less_follows_the_previous_one_by_default() -> None:
    assert NoRecordingSettings().jitter == 0.06


def test_how_takes_are_cut_and_laid_comes_from_the_recording_section(tmp_path: Path) -> None:
    section = 'adapter = "files"\nsilence = 2.0\nlongest = 60.0\npatience = 0.25\njitter = 0.0\n'
    assert recording_of(tmp_path, section) == FilesRecordingSettings(
        silence=2.0, longest=60.0, patience=0.25, jitter=0.0
    )


def test_a_silence_of_no_time_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="silence"):
        _ = FilesRecordingSettings(silence=0.0)


def test_a_negative_jitter_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="jitter"):
        _ = FilesRecordingSettings(jitter=-0.01)


def test_local_control_listens_on_the_session_bus_by_default(config_file: Path) -> None:
    assert load_settings(config_file).local_control.adapter == "dbus"


def test_a_timer_and_a_task_are_the_kinds_of_notification_by_default(config_file: Path) -> None:
    assert load_settings(config_file).local_control.notifications == {"timer": 60.0, "task": 600.0}


def test_local_control_may_be_left_out() -> None:
    assert LocalControlSettings.model_validate({"adapter": "none"}).adapter == "none"


def test_a_kind_of_notification_may_be_added_with_its_delay() -> None:
    assert LocalControlSettings.model_validate({"notifications": {"mail": 30}}).notifications == {"mail": 30.0}


def test_a_kind_of_notification_that_never_waits_is_refused() -> None:
    with pytest.raises(ValidationError, match="notifications"):
        _ = LocalControlSettings.model_validate({"notifications": {"timer": 0}})


def test_local_control_with_no_kind_of_notification_is_refused() -> None:
    with pytest.raises(ValidationError, match="notifications"):
        _ = LocalControlSettings.model_validate({"notifications": {}})


def input_processing_of(tmp_path: Path, section: str) -> InputProcessingSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[input_processing]\n" + section, encoding="utf-8")
    return load_settings(path).input_processing


def test_what_is_heard_is_not_processed_by_default(config_file: Path) -> None:
    assert load_settings(config_file).input_processing == NoInputProcessingSettings()


def test_the_reference_comes_half_a_second_after_it_was_played_by_default() -> None:
    assert NoInputProcessingSettings().reference_delay == 0.5


def test_a_sound_late_by_sixty_milliseconds_or_less_follows_the_previous_one_in_the_reference_by_default() -> None:
    assert NoInputProcessingSettings().jitter == 0.06


def test_livekit_is_told_the_echo_comes_180_milliseconds_after_the_reference_by_default() -> None:
    assert LiveKitSettings().stream_delay == 0.18


def test_the_echo_is_cancelled_by_livekit_when_its_adapter_is_chosen(tmp_path: Path) -> None:
    assert input_processing_of(tmp_path, 'adapter = "livekit"\n') == LiveKitInputProcessingSettings()


def test_the_alignment_of_the_reference_comes_from_its_section(tmp_path: Path) -> None:
    section = (
        'adapter = "livekit"\nreference_delay = 0.45\njitter = 0.0\n[input_processing.livekit]\nstream_delay = 0.23\n'
    )
    assert input_processing_of(tmp_path, section) == LiveKitInputProcessingSettings(
        reference_delay=0.45, jitter=0.0, livekit=LiveKitSettings(stream_delay=0.23)
    )


def test_a_negative_reference_delay_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="reference_delay"):
        _ = NoInputProcessingSettings(reference_delay=-0.01)


def test_a_negative_jitter_of_the_reference_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="jitter"):
        _ = NoInputProcessingSettings(jitter=-0.01)


def test_a_stream_delay_beyond_what_webrtc_takes_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="stream_delay"):
        _ = LiveKitSettings(stream_delay=0.501)


def test_the_livekit_settings_without_their_adapter_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="livekit"):
        _ = input_processing_of(tmp_path, "[input_processing.livekit]\nstream_delay = 0.1\n")


def test_the_echo_cancellation_is_turned_on_from_the_environment(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_INPUT_PROCESSING__ADAPTER", "livekit")
    assert load_settings(config_file).input_processing == LiveKitInputProcessingSettings()
