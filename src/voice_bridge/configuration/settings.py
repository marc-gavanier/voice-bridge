import tomllib
from pathlib import Path
from typing import Annotated, ClassVar, Literal, Self, cast, override

from platformdirs import (
    user_cache_path,
    user_config_path,
    user_data_path,
    user_log_path,
    user_runtime_path,
    user_state_path,
)
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    HttpUrl,
    JsonValue,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    Tag,
    model_validator,
)
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

APP_NAME = "voice-bridge"

type Language = Literal["ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt"]

LANGUAGES: tuple[Language, ...] = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")
DEFAULT_LANGUAGE: Language = "en"
DEFAULT_STOP_FLAG = user_runtime_path(APP_NAME) / "stop"
DEFAULT_LOG_FILE = user_log_path(APP_NAME) / f"{APP_NAME}.log"
DEFAULT_ACTIVITY_SOCKET = user_runtime_path(APP_NAME) / "activity.sock"
DEFAULT_SILERO_URL = (
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "4c00cd14be0ff5b8bd6846a6eec72741aac837f2/src/silero_vad/data/silero_vad.onnx"
)

type Retention = PositiveInt | Literal["forever"]

type ClaudeModel = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9.-]*(\[1m\])?$")]


def _keys_of(data: object) -> set[str]:
    return {str(key) for key in cast("dict[object, object]", data)} if isinstance(data, dict) else set()


def _refused_if_removed(data: object, removed_keys: dict[str, str]) -> object:
    removed = sorted(removed_keys.keys() & _keys_of(data))
    if removed:
        raise ValueError("; ".join(removed_keys[key] for key in removed))
    return data


class Section(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class MumbleSettings(Section):
    host: str
    port: int = 64738
    password: SecretStr
    username: str = "claude"
    server_certificate: Path
    speaker_certificate_hash: str


class MumbleTransportSettings(Section):
    adapter: Literal["mumble"] = "mumble"
    mumble: MumbleSettings


def _transport_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "mumble")


type TransportSettings = Annotated[
    Annotated[MumbleTransportSettings, Tag("mumble")],
    Discriminator(_transport_adapter),
]


class OpenAISpeechSettings(Section):
    url: HttpUrl = HttpUrl("http://127.0.0.1:8123")
    model: str = "mistralai/Voxtral-4B-TTS-2603"
    voice: str | None = None
    timeout: PositiveFloat = 120.0
    connect_timeout: PositiveFloat = 5.0
    first_audio_timeout: PositiveFloat = 10.0
    health: str = "/health"

    @model_validator(mode="after")
    def _the_connection_is_bounded_by_the_timeout(self) -> Self:
        if self.connect_timeout > self.timeout:
            message = "connect_timeout must not exceed timeout"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _the_first_audio_is_bounded_by_the_timeout(self) -> Self:
        if self.first_audio_timeout > self.timeout:
            message = "first_audio_timeout must not exceed timeout"
            raise ValueError(message)
        return self


REMOVED_SPEECH_SYNTHESIS_KEYS: dict[str, str] = {
    "speed": "speech_synthesis.speed became speed in [post_processing]",
}


class SpeechSynthesisSettings(Section):
    adapter: Literal["openai"] = "openai"
    gain: float = 1.0
    openai: OpenAISpeechSettings = OpenAISpeechSettings()

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_SPEECH_SYNTHESIS_KEYS)


class PostProcessingSettings(Section):
    adapter: Literal["ffmpeg"] = "ffmpeg"
    speed: Annotated[float, Field(ge=0.5, le=2.0)] = 1.0


class FasterWhisperSettings(Section):
    model: str = "large-v3-turbo"
    revision: str | None = None
    device: Literal["auto", "cuda", "cpu"] = "auto"
    compute_type: str = "default"


class SpeechRecognitionSettings(Section):
    adapter: Literal["faster_whisper"] = "faster_whisper"
    faster_whisper: FasterWhisperSettings = FasterWhisperSettings()


class SileroSettings(Section):
    url: HttpUrl = HttpUrl(DEFAULT_SILERO_URL)
    hash: str = "sha256:597d30b3ec076608d059477bb14cfeffdf951bf5cae370d38f65d33bbfe82004"
    voice_probability: float = 0.5


class VoiceActivitySettings(Section):
    adapter: Literal["silero"] = "silero"
    volume_threshold: float = 500.0
    longest: float = 30.0
    shortest_voice: float = 0.3
    preroll: float = 0.3
    barge_in: float = 0.5
    barge_window: float = 1.0
    silero: SileroSettings = SileroSettings()

    @model_validator(mode="after")
    def _an_interruption_is_never_dismissed(self) -> Self:
        if self.shortest_voice > self.barge_in:
            message = "shortest_voice must not exceed barge_in"
            raise ValueError(message)
        return self


class SmartTurnSettings(Section):
    model: str = "pipecat-ai/smart-turn-v3"
    file: str = "smart-turn-v3.2-cpu.onnx"
    revision: str = "f766f81d3cfdf7737ac64aad813d91bbfd56bf93"
    short_pause: float = 0.2
    unfinished_silence: float = 2.0
    turn_threshold: float = 0.5


class EndOfTurnSection(Section):
    silence: float = 0.8
    settle: float = 1.2


class SilenceEndOfTurnSettings(EndOfTurnSection):
    adapter: Literal["silence"] = "silence"


class SmartTurnEndOfTurnSettings(EndOfTurnSection):
    adapter: Literal["smart_turn"] = "smart_turn"
    smart_turn: SmartTurnSettings = SmartTurnSettings()

    @model_validator(mode="after")
    def _a_short_pause_comes_before_the_silence(self) -> Self:
        if self.smart_turn.short_pause >= self.silence:
            message = "short_pause must be shorter than silence"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _an_unfinished_turn_waits_longer_than_the_silence(self) -> Self:
        if self.smart_turn.unfinished_silence <= self.silence:
            message = "unfinished_silence must be longer than silence"
            raise ValueError(message)
        return self


def _end_of_turn_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "silence")


type EndOfTurnSettings = Annotated[
    Annotated[SilenceEndOfTurnSettings, Tag("silence")] | Annotated[SmartTurnEndOfTurnSettings, Tag("smart_turn")],
    Discriminator(_end_of_turn_adapter),
]


class NoEchoFilterSettings(Section):
    adapter: Literal["none"] = "none"


class RapidfuzzEchoFilterSettings(Section):
    adapter: Literal["rapidfuzz"] = "rapidfuzz"
    window: PositiveFloat = 20.0
    fewest_words: PositiveInt = 4
    likeness: Annotated[float, Field(gt=0.0, le=1.0)] = 0.75


def _echo_filter_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "rapidfuzz")


type EchoFilterSettings = Annotated[
    Annotated[NoEchoFilterSettings, Tag("none")] | Annotated[RapidfuzzEchoFilterSettings, Tag("rapidfuzz")],
    Discriminator(_echo_filter_adapter),
]


class FileSettings(Section):
    path: Path


type Directories = Annotated[tuple[Annotated[Path, AfterValidator(Path.expanduser)], ...], Field(min_length=1)]


class FolderSettings(Section):
    directories: Directories


class FileSourceSettings(Section):
    adapter: Literal["file"] = "file"
    file: FileSettings


class FolderSourceSettings(Section):
    adapter: Literal["folder"] = "folder"
    folder: FolderSettings


type AudioSourceSettings = Annotated[FileSourceSettings | FolderSourceSettings, Field(discriminator="adapter")]


class HoldMusicSettings(Section):
    delay: float = 2.0
    volume: float = 0.3
    fade_in: NonNegativeFloat = 1.0
    fade_out: NonNegativeFloat = 0.3
    source: AudioSourceSettings | None = None


class PipeWireSettings(Section):
    program: str = "pw-record"
    sink: Annotated[str, Field(min_length=1)] = APP_NAME
    description: str = APP_NAME
    target: str | None = None
    latency: str = "20ms"


class ToolSoundSection(Section):
    held: PositiveFloat = 0.2
    lowered: Annotated[float, Field(ge=0.0, lt=1.0)] = 0.3
    drop: PositiveFloat = 0.15
    fade: PositiveFloat = 10.0
    quiet: NonNegativeFloat = 2.0
    rise: PositiveFloat = 1.5


class NoToolSoundSettings(ToolSoundSection):
    adapter: Literal["none"] = "none"


class PipeWireToolSoundSettings(ToolSoundSection):
    adapter: Literal["pipewire"] = "pipewire"
    pipewire: PipeWireSettings = PipeWireSettings()


def _tool_sound_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "pipewire")


type ToolSoundSettings = Annotated[
    Annotated[NoToolSoundSettings, Tag("none")] | Annotated[PipeWireToolSoundSettings, Tag("pipewire")],
    Discriminator(_tool_sound_adapter),
]


REMOVED_CLIP_KEYS: dict[str, str] = {
    "directory": (
        'clips.directory became directories in [clips.source.folder], a list: directories = ["/path/to/clips"]'
    ),
    "largest": "clips.largest is gone: a clip is streamed, whatever its size",
    "longest": "clips.longest is gone: a clip is streamed, whatever its length",
}


class ClipsSettings(Section):
    volume: NonNegativeFloat = 1.0
    source: FolderSourceSettings = FolderSourceSettings(
        folder=FolderSettings(directories=(user_state_path(APP_NAME) / "clips",))
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_CLIP_KEYS)


class ClaudeCodeSettings(Section):
    model: ClaudeModel | None = None
    subagent_model: ClaudeModel | None = None
    unanswered_after: PositiveFloat = 10.0
    claude_pid: int | None = None
    activity_socket: Path = DEFAULT_ACTIVITY_SOCKET
    instructions_file: Path = user_config_path(APP_NAME) / "instructions.md"
    stop_flag: Path = DEFAULT_STOP_FLAG


class AssistantSettings(Section):
    adapter: Literal["claude_code"] = "claude_code"
    claude_code: ClaudeCodeSettings = ClaudeCodeSettings()


class OnnxEncoderSettings(Section):
    model: str = "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
    file: str = "model_optimized.onnx"
    tokenizer: str = "tokenizer.json"
    revision: str = "faf4aa4225822f3bc6376869cb1164e8e3feedd0"


class UnderstandingSettings(Section):
    adapter: Literal["onnx"] = "onnx"
    threshold: float = 0.6
    onnx: OnnxEncoderSettings = OnnxEncoderSettings()


class OpenTelemetrySettings(Section):
    directory: Path = user_state_path(APP_NAME) / "telemetry"
    retention: Retention = 30


class TelemetrySettings(Section):
    adapter: Literal["opentelemetry"] = "opentelemetry"
    opentelemetry: OpenTelemetrySettings = OpenTelemetrySettings()


type Alias = Annotated[str, Field(pattern=r"^\w[\w -]*$", max_length=64)]
type BusName = Annotated[str, Field(pattern=r"^[A-Za-z_][\w-]*(\.[A-Za-z_][\w-]*)+$", max_length=255)]
type SheetSource = Literal["mcp", "dbus", "cobra", "argcomplete"]

DEFAULT_SHEET_SOURCES: tuple[SheetSource, ...] = ("mcp", "dbus", "cobra", "argcomplete")


class McpServerSettings(Section):
    command: str
    args: tuple[str, ...] = ()


class ToolSettings(Section):
    alias: Alias
    command: str | None = None
    mcp: McpServerSettings | None = None
    dbus: BusName | None = None

    @model_validator(mode="after")
    def _a_tool_is_reached_some_way(self) -> Self:
        if self.command is None and self.mcp is None and self.dbus is None:
            message = f"tool {self.alias!r} needs a command, an mcp server or a dbus name"
            raise ValueError(message)
        return self


class McpSheetSettings(Section):
    timeout: PositiveFloat = 10.0


class DbusSheetSettings(Section):
    timeout: PositiveFloat = 5.0
    largest: PositiveInt = 64


class CompletionSheetSettings(Section):
    timeout: PositiveFloat = 5.0
    depth: Annotated[int, Field(ge=1, le=3)] = 2
    largest: PositiveInt = 500


class CommandSheetsSettings(Section):
    directory: Annotated[Path, AfterValidator(Path.expanduser)] = user_data_path(APP_NAME) / "sheets"
    sources: tuple[SheetSource, ...] = DEFAULT_SHEET_SOURCES
    mcp: McpSheetSettings = McpSheetSettings()
    dbus: DbusSheetSettings = DbusSheetSettings()
    cobra: CompletionSheetSettings = CompletionSheetSettings()
    argcomplete: CompletionSheetSettings = CompletionSheetSettings()

    @model_validator(mode="after")
    def _each_source_is_tried_once(self) -> Self:
        if len(set(self.sources)) != len(self.sources):
            message = "command_sheets.sources lists a source twice"
            raise ValueError(message)
        return self


class Settings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="VOICE_BRIDGE_", env_nested_delimiter="__", extra="forbid", frozen=True
    )

    language: Language = DEFAULT_LANGUAGE
    transport: TransportSettings
    speech_synthesis: SpeechSynthesisSettings = SpeechSynthesisSettings()
    post_processing: PostProcessingSettings = PostProcessingSettings()
    speech_recognition: SpeechRecognitionSettings = SpeechRecognitionSettings()
    voice_activity: VoiceActivitySettings = VoiceActivitySettings()
    end_of_turn: EndOfTurnSettings = SilenceEndOfTurnSettings()
    echo_filter: EchoFilterSettings = RapidfuzzEchoFilterSettings()
    hold_music: HoldMusicSettings = HoldMusicSettings()
    clips: ClipsSettings = ClipsSettings()
    tool_sound: ToolSoundSettings = PipeWireToolSoundSettings()
    understanding: UnderstandingSettings = UnderstandingSettings()
    assistant: AssistantSettings = AssistantSettings()
    log_file: Path = DEFAULT_LOG_FILE
    log_retention: Retention = 30
    logging: dict[str, JsonValue] | None = None
    telemetry: TelemetrySettings = TelemetrySettings()
    hang_after: PositiveFloat = 30.0
    cache_directory: Path = user_cache_path(APP_NAME)
    tools: tuple[ToolSettings, ...] = ()
    command_sheets: CommandSheetsSettings = CommandSheetsSettings()

    @model_validator(mode="after")
    def _each_alias_names_one_tool(self) -> Self:
        aliases = [tool.alias.casefold() for tool in self.tools]
        if len(set(aliases)) != len(aliases):
            message = "two tools share an alias"
            raise ValueError(message)
        return self

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (env_settings, init_settings)


def default_config_file() -> Path:
    return user_config_path(APP_NAME) / "config.toml"


def load_settings(config_file: Path) -> Settings:
    from_file = tomllib.loads(config_file.read_text(encoding="utf-8")) if config_file.exists() else {}
    return Settings.model_validate(from_file)
