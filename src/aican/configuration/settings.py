import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Literal, Self, cast, override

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

if TYPE_CHECKING:
    from pydantic.config import JsonDict

APP_NAME = "aican"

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


def _without_default(schema: JsonDict) -> None:
    _ = schema.pop("default", None)


class Section(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class MumbleSettings(Section):
    host: str = Field(description="The Mumble server's host name or address.")
    port: int = Field(default=64738, description="The Mumble server's port.")
    password: SecretStr = Field(description="The server password.")
    username: str = Field(default="claude", description="The bridge's name on the server.")
    server_certificate: Path = Field(
        description=(
            "The server certificate the bridge trusts, a PEM file: the bridge pins it rather than "
            "checking the server's name (ADR-003)."
        )
    )
    speaker_certificate_hash: str = Field(
        description="The certificate hash of the one person the bridge listens to, as Mumble shows it."
    )


class MumbleTransportSettings(Section):
    adapter: Literal["mumble"] = Field(
        default="mumble", description="What carries the voice between you and the bridge; Mumble is the only adapter."
    )
    mumble: MumbleSettings = Field(description="The Mumble adapter's settings.")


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
    url: HttpUrl = Field(
        default=HttpUrl("http://127.0.0.1:8123"),
        description=(
            "The speech server: Voxtral by default, or any server with the OpenAI speech API (`POST "
            "/v1/audio/speech`) that streams raw PCM for the replies, with vLLM-Omni's `stream` field, "
            "and returns WAV for the acknowledgements and announcements."
        ),
    )
    model: str = Field(default="mistralai/Voxtral-4B-TTS-2603", description="The model the speech server is asked for.")
    voice: str | None = Field(
        default=None,
        description=(
            "A voice of the speech server, such as Voxtral's `neutral_female` or `fr_female`; unset, the language's."
        ),
    )
    timeout: PositiveFloat = Field(
        default=120.0,
        description=(
            "Seconds the bridge waits on the speech server for any step of a request, reading a whole "
            "acknowledgement or announcement among them, before giving up on it; never below "
            "`connect_timeout` and `first_audio_timeout`."
        ),
    )
    connect_timeout: PositiveFloat = Field(
        default=5.0,
        description=(
            "Seconds the bridge waits for the speech server to accept the connection before giving up on "
            "the sentence and going on to the next. A cautious value rather than a measured one: it "
            "leaves room for the two retries of a lost connection request that Linux sends after one and "
            "three seconds."
        ),
    )
    first_audio_timeout: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds the bridge waits from the request, connection included, to the first audio of a "
            "reply's sentence before giving up on it and going on to the next; once the audio flows, only"
            " `timeout` applies. Over 3,120 sentences the first audio came in 0.22 s at the 99th "
            "percentile and 0.43 s at most (ADR-035)."
        ),
    )
    health: str = Field(
        default="/health",
        description=(
            "The route the bridge polls at start until the speech server answers, and asks before each "
            "reply of Claude's; empty for a server without one, which is then taken as ready."
        ),
    )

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
    adapter: Literal["openai"] = Field(
        default="openai", description="What voices the replies; a client of the OpenAI speech API is the only adapter."
    )
    gain: float = Field(default=1.0, description="Loudness of the speech; values above 1 raise it without clipping.")
    openai: OpenAISpeechSettings = Field(
        default=OpenAISpeechSettings(),
        description="The OpenAI speech API adapter's settings.",
        json_schema_extra=_without_default,
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_SPEECH_SYNTHESIS_KEYS)


class CompressorSettings(Section):
    enabled: bool = Field(
        default=False,
        description=(
            "Whether FFmpeg's acompressor narrows the gap between the loud and the soft parts of the voice, "
            "right after its pace; off, the voice keeps the dynamics the speech server gave it (ADR-073)."
        ),
    )
    threshold: Annotated[float, Field(ge=-60.0, le=0.0)] = Field(
        default=-20.0,
        description="Level in dBFS, from -60 to 0, above which the voice is compressed.",
    )
    ratio: Annotated[float, Field(ge=1.0, le=20.0)] = Field(
        default=3.0,
        description="How much a level above the threshold is reduced, from 1 to 20: 3 turns 3 dB above into 1.",
    )
    attack: Annotated[float, Field(ge=0.01, le=2000.0)] = Field(
        default=10.0,
        description="Milliseconds, from 0.01 to 2000, the compression takes to set in once the voice is too loud.",
    )
    release: Annotated[float, Field(ge=0.01, le=9000.0)] = Field(
        default=150.0,
        description="Milliseconds, from 0.01 to 9000, the compression takes to let go once the voice is soft again.",
    )
    makeup: Annotated[float, Field(ge=0.0, le=36.0)] = Field(
        default=4.0,
        description="Gain in dB, from 0 to 36, given back to the whole voice after the compression.",
    )


class PostProcessingSettings(Section):
    adapter: Literal["ffmpeg"] = Field(
        default="ffmpeg",
        description=(
            "What shapes the voice the speech server returns before it is played; FFmpeg's filters, "
            "through PyAV, are the only adapter, and need no settings of their own (ADR-050)."
        ),
    )
    speed: Annotated[float, Field(ge=0.5, le=2.0)] = Field(
        default=1.0,
        description=(
            "Pace of the speech, from 0.5 to 2.0: 1.2 speaks a fifth faster at the same pitch. The speech"
            " server is asked for no speed; changing it voices the cached acknowledgements and "
            "announcements again (ADR-027)."
        ),
    )
    compressor: CompressorSettings = Field(
        default=CompressorSettings(),
        description=(
            "The compressor of the voice, off by default; changing it voices the cached acknowledgements and "
            "announcements again."
        ),
        json_schema_extra=_without_default,
    )


class FasterWhisperSettings(Section):
    model: str = Field(default="large-v3-turbo", description="The faster-whisper model.")
    revision: str | None = Field(
        default=None,
        description="The commit, branch or tag of the model's Hugging Face repository to download; unset, `main`.",
    )
    device: Literal["auto", "cuda", "cpu"] = Field(default="auto", description="Where the model runs.")
    compute_type: str = Field(
        default="default", description="The precision the model runs at, as CTranslate2 names it."
    )


class SpeechRecognitionSettings(Section):
    adapter: Literal["faster_whisper"] = Field(
        default="faster_whisper", description="What transcribes your sentences; faster-whisper is the only adapter."
    )
    faster_whisper: FasterWhisperSettings = Field(
        default=FasterWhisperSettings(),
        description="The faster-whisper adapter's settings.",
        json_schema_extra=_without_default,
    )


class SileroSettings(Section):
    url: HttpUrl = Field(
        default=HttpUrl(DEFAULT_SILERO_URL), description="Where Silero's model is downloaded from on first start."
    )
    hash: str = Field(
        default="sha256:597d30b3ec076608d059477bb14cfeffdf951bf5cae370d38f65d33bbfe82004",
        description="The hash the download must match, in pooch's `algorithm:digest` form, or the start stops.",
    )
    voice_probability: float = Field(
        default=0.5,
        description=(
            "The probability, as Silero scores it, from which a sound counts as voice, if it is also loud enough."
        ),
    )


class VoiceActivitySettings(Section):
    adapter: Literal["silero"] = Field(
        default="silero", description="What tells voice from noise; Silero VAD is the only adapter."
    )
    volume_threshold: float = Field(
        default=500.0, description="The loudness below which a sound is never voice, whatever the detector scores."
    )
    longest: float = Field(
        default=30.0, description="Seconds after which an utterance is cut, even if the voice goes on."
    )
    shortest_voice: float = Field(
        default=0.3,
        description=(
            "Seconds of voice under which an utterance is dropped as noise; never above `barge_in`, since"
            " an interruption could then be dismissed as too short."
        ),
    )
    preroll: float = Field(
        default=0.3, description="Seconds of audio kept before the voice starts, so its first syllable is heard."
    )
    barge_in: float = Field(default=0.5, description="Seconds of voice that interrupt what the bridge plays.")
    barge_window: float = Field(default=1.0, description="Seconds within which that voice must add up to interrupt.")
    silero: SileroSettings = Field(
        default=SileroSettings(), description="The Silero VAD adapter's settings.", json_schema_extra=_without_default
    )

    @model_validator(mode="after")
    def _an_interruption_is_never_dismissed(self) -> Self:
        if self.shortest_voice > self.barge_in:
            message = "shortest_voice must not exceed barge_in"
            raise ValueError(message)
        return self


class SmartTurnSettings(Section):
    model: str = Field(
        default="pipecat-ai/smart-turn-v3", description="The Hugging Face repository of Smart Turn's model."
    )
    file: str = Field(default="smart-turn-v3.2-cpu.onnx", description="The ONNX file in that repository.")
    revision: str = Field(
        default="f766f81d3cfdf7737ac64aad813d91bbfd56bf93",
        description="The commit, branch or tag of the repository to download.",
    )
    short_pause: float = Field(
        default=0.2,
        description=(
            "The pause after which Smart Turn is asked whether you have finished, shorter than `end_of_turn.silence`."
        ),
    )
    unfinished_silence: float = Field(
        default=2.0,
        description=(
            "The silence that ends a sentence Smart Turn judged unfinished, longer than "
            "`end_of_turn.silence`, so a pause mid-thought does not cut it."
        ),
    )
    turn_threshold: float = Field(default=0.5, description="The probability above which the turn counts as finished.")


class EndOfTurnSection(Section):
    silence: float = Field(
        default=0.8, description="The silence, in seconds, that ends a sentence, and Smart Turn's fallback."
    )
    settle: float = Field(
        default=1.2,
        description=(
            "The silence after the end of your voice before your words reach Claude with their "
            "acknowledgement; speaking again within it holds them back and joins the next words to them, "
            "so a pause mid-thought is neither answered nor sent in pieces. Every reply comes that much "
            "later."
        ),
    )


class SilenceEndOfTurnSettings(EndOfTurnSection):
    adapter: Literal["silence"] = Field(default="silence", description="What ends a sentence: here, the silence alone.")


class SmartTurnEndOfTurnSettings(EndOfTurnSection):
    adapter: Literal["smart_turn"] = Field(
        default="smart_turn",
        description=(
            "What ends a sentence: here, Smart Turn, when it judges after a short pause that you have "
            "finished, the silence staying as a fallback. Its model, 9 MB, is downloaded from Hugging "
            "Face on first start."
        ),
    )
    smart_turn: SmartTurnSettings = Field(
        default=SmartTurnSettings(),
        description="The Smart Turn adapter's settings.",
        json_schema_extra=_without_default,
    )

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
    adapter: Literal["none"] = Field(default="none", description="Lets every transcript through.")


class RapidfuzzEchoFilterSettings(Section):
    adapter: Literal["rapidfuzz"] = Field(
        default="rapidfuzz",
        description=(
            "Recognises the bridge's own sentences heard back by the speaker's microphone by comparing "
            "each transcript with what the bridge said. With headphones nothing comes back, and the "
            "filter only risks dropping words of yours that repeat four or more words of a sentence said "
            "just before."
        ),
    )
    window: PositiveFloat = Field(
        default=20.0,
        description=(
            "How long after a sentence begins to play its words may come back, in seconds: the length of "
            "the sentence, the silence that ends an utterance and the transcription."
        ),
    )
    fewest_words: PositiveInt = Field(
        default=4,
        description=(
            "The fewest words compared as a fragment of what was said; fewer are an echo only when they "
            "match one whole sentence."
        ),
    )
    likeness: Annotated[float, Field(gt=0.0, le=1.0)] = Field(
        default=0.75,
        description=(
            "How alike, above 0 and at most 1, a transcript must be with what was said to be dropped. The"
            " one known echo of the trial of #35 scores 0.82; the speaker's own sentences tried in the "
            "tests score 0.68 and below."
        ),
    )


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
    path: Path = Field(description="An audio file, in any format FFmpeg reads.")


type Directories = Annotated[tuple[Annotated[Path, AfterValidator(Path.expanduser)], ...], Field(min_length=1)]


class FolderSettings(Section):
    directories: Directories = Field(
        description=(
            "Folders whose audio files, subfolders included, are read, at least one, a leading `~` "
            "standing for the home directory."
        )
    )


class FileSourceSettings(Section):
    adapter: Literal["file"] = Field(default="file", description="Audio from one file.")
    file: FileSettings = Field(description="The file adapter's settings.")


class FolderSourceSettings(Section):
    adapter: Literal["folder"] = Field(default="folder", description="Audio from folders.")
    folder: FolderSettings = Field(description="The folder adapter's settings.")


class StreamSettings(Section):
    url: HttpUrl = Field(
        description=(
            "The address of an HTTP or HTTPS audio stream, such as an Icecast or Shoutcast mount, in any "
            "format FFmpeg reads; it is opened at each hold and closed when the hold ends."
        )
    )
    timeout: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds the opening of the stream, or any read from it, may take before the rest of the hold "
            "falls silent; a stream that drops is reconnected within as long."
        ),
    )


class StreamSourceSettings(Section):
    adapter: Literal["stream"] = Field(default="stream", description="Audio from a live stream, such as a radio.")
    stream: StreamSettings = Field(description="The stream adapter's settings.")


class SubsonicSettings(Section):
    url: HttpUrl = Field(
        description="The address of a server of the Subsonic API, such as Navidrome, without its `/rest` path."
    )
    user: str = Field(description="The user whose library the songs come from.")
    password: SecretStr = Field(
        description=(
            "That user's password, best given as `AICAN_HOLD_MUSIC__SOURCE__SUBSONIC__PASSWORD` rather "
            "than in the file; only a token salted afresh for each request is sent, never the password."
        )
    )
    batch: Annotated[int, Field(ge=1, le=500)] = Field(
        default=50, description="How many random songs are asked at once, at most the 500 Subsonic allows."
    )
    genre: str | None = Field(default=None, description="Only songs of this genre; unset, any genre.")
    from_year: int | None = Field(default=None, description="Only songs from this year on; unset, any year.")
    to_year: int | None = Field(default=None, description="Only songs up to this year; unset, any year.")
    music_folder_id: str | None = Field(
        default=None, description="Only songs of the library's folder with this id; unset, every folder."
    )
    stream_format: str | None = Field(
        default=None,
        description="The format the server transcodes the songs to, such as `opus` or `mp3`; unset, its own choice.",
    )
    max_bit_rate: PositiveInt | None = Field(
        default=None, description="The highest bit rate, in kbit/s, the server streams at; unset, its own choice."
    )
    timeout: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds a request to the server, the opening of a song or any read from it may take before the "
            "rest of the hold falls silent."
        ),
    )


class SubsonicSourceSettings(Section):
    adapter: Literal["subsonic"] = Field(
        default="subsonic", description="Songs drawn at random from a library served with the Subsonic API."
    )
    subsonic: SubsonicSettings = Field(description="The Subsonic adapter's settings.")


type AudioSourceSettings = Annotated[
    FileSourceSettings | FolderSourceSettings | StreamSourceSettings | SubsonicSourceSettings,
    Field(discriminator="adapter"),
]


class HoldMusicSettings(Section):
    delay: float = Field(
        default=2.0,
        description=(
            "How long after Claude starts working, or after the end of its voice, the music starts, in seconds."
        ),
    )
    volume: float = Field(default=0.3, description="The music's loudness, below the voice's.")
    fade_in: NonNegativeFloat = Field(default=1.0, description="Seconds the music takes to rise.")
    fade_out: NonNegativeFloat = Field(
        default=0.3,
        description=(
            "Seconds the music takes to fall; the fall plays before a reply's voice and delays it by as much."
        ),
    )
    source: AudioSourceSettings | None = Field(
        default=None,
        description=(
            "Where the music played while you wait for a reply comes from: a file, looped, folders, whose "
            "files play in a shuffled order, each pass through them reshuffled, or a live stream such as a "
            "radio, or the songs of a Subsonic server such as Navidrome, drawn at random; the audio is "
            "decoded as it plays, and each hold picks up where the last one stopped, except a live stream, "
            "opened again at each hold. Without it, no music plays."
        ),
    )
    startup_source: AudioSourceSettings | None = Field(
        default=None,
        description=(
            "Where the music played while the speech server is still loading comes from, with the same choices "
            "as `source`; pick a sound unlike the hold music, so that a slow start is not mistaken for the "
            "assistant at work. It plays at the volume and fades of the hold music, after the recorded notice "
            "that the voice is starting, and stops once the voice is ready. Without it, nothing plays after the "
            "notice."
        ),
    )


class PipeWireSettings(Section):
    program: str = Field(default="pw-record", description="The program run to capture the sound.")
    sink: Annotated[str, Field(min_length=1)] = Field(
        default=APP_NAME, description="The name of the output the bridge creates, which a program is pointed at."
    )
    description: str = Field(default=APP_NAME, description="The name the desktop shows for that output.")
    target: str | None = Field(
        default=None,
        description=(
            "An existing output, by its node name such as `alsa_output.usb-…`, whose sound is taken "
            "instead of creating one; `pactl list short sinks` lists them."
        ),
    )
    latency: str = Field(default="20ms", description="The latency the program asks of PipeWire.")


REMOVED_TOOL_SOUND_KEYS: dict[str, str] = {
    key: f"tool_sound.{key} moved to ducking.{key}, which every sound below the voice shares"
    for key in ("lowered", "drop", "fade", "quiet", "rise")
}


class ToolSoundSection(Section):
    held: PositiveFloat = Field(
        default=0.2,
        description=(
            "The most of that sound held ahead, in seconds; beyond, the oldest is dropped, so the sound "
            "never drifts late."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_TOOL_SOUND_KEYS)


class DuckingSettings(Section):
    lowered: Annotated[float, Field(ge=0.0, lt=1.0)] = Field(
        default=0.3,
        description=(
            "The level, from 0 to below 1, that a sound drops to as soon as a sound of a higher priority "
            "plays or you speak."
        ),
    )
    drop: PositiveFloat = Field(default=0.15, description="The seconds the drop takes.")
    fade: PositiveFloat = Field(
        default=5.0,
        description="The seconds it then takes to fade from that level to nothing while the higher sound lasts.",
    )
    quiet: NonNegativeFloat = Field(default=0.5, description="The seconds of quiet before it comes back.")
    rise: PositiveFloat = Field(default=1.5, description="The seconds it takes to rise from nothing to its full level.")


class NoToolSoundSettings(ToolSoundSection):
    adapter: Literal["none"] = Field(default="none", description="Leaves the sound of your programs out.")


class PipeWireToolSoundSettings(ToolSoundSection):
    adapter: Literal["pipewire"] = Field(
        default="pipewire",
        description="Runs `pw-record` as an output of the bridge's own, or takes the sound of an existing one.",
    )
    pipewire: PipeWireSettings = Field(
        default=PipeWireSettings(), description="The PipeWire adapter's settings.", json_schema_extra=_without_default
    )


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


class LocalControlSettings(Section):
    adapter: Literal["dbus", "none"] = Field(
        default="dbus",
        description=(
            "How your own programs, such as a timer, reach the bridge: `dbus`, the interface "
            "`io.github.tin_can_agents.Aican` on your session bus, or `none`."
        ),
    )
    notifications: Annotated[dict[str, PositiveFloat], Field(min_length=1)] = Field(
        default={"timer": 60.0, "task": 600.0},
        description=(
            "The kinds of notification a program may ask the bridge to say, each with the seconds it may"
            " wait for a pause; after them it is never said, and Claude is told so."
        ),
    )


REMOVED_CLIP_KEYS: dict[str, str] = {
    "directory": (
        'clips.directory became directories in [clips.source.folder], a list: directories = ["/path/to/clips"]'
    ),
    "largest": "clips.largest is gone: a clip is streamed, whatever its size",
    "longest": "clips.longest is gone: a clip is streamed, whatever its length",
}


class ClipsSettings(Section):
    volume: NonNegativeFloat = Field(
        default=1.0,
        description=(
            "Loudness of the clips, as the file has it by default; the speech's `gain` does not apply to them."
        ),
    )
    source: FolderSourceSettings = Field(
        default=FolderSourceSettings(folder=FolderSettings(directories=(user_state_path(APP_NAME) / "clips",))),
        description=(
            "Where Claude's `play` tool reads audio files; the folder is the only adapter, since the "
            "tool's description tells Claude the directories a file must be in. A directory may itself be"
            " a link to another one; a link inside them to a file outside every directory is refused."
        ),
        json_schema_extra={"default": {"adapter": "folder", "folder": {"directories": ["~/.local/state/aican/clips"]}}},
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_CLIP_KEYS)


class ClaudeCodeSettings(Section):
    model: ClaudeModel | None = Field(
        default=None,
        description=(
            "The model of the Claude Code session that talks to you, an alias such as `sonnet` or a full "
            "name, passed as the `model` key of the settings `aican-claude-settings` writes; "
            "unset, Claude Code picks it from its own settings. `/model` still changes it during the "
            "session (ADR-031)."
        ),
    )
    subagent_model: ClaudeModel | None = Field(
        default=None,
        description=(
            "The model of the background agents that get none another way, passed as "
            "`CLAUDE_CODE_SUBAGENT_MODEL`; unset, they run on the session's model. A model Claude passes "
            "when it starts an agent, or an agent's own `model` field, wins over it."
        ),
    )
    unanswered_after: PositiveFloat = Field(
        default=10.0,
        description=(
            "Seconds after words reach a Claude Code none of whose hooks has been heard yet, before the "
            "bridge says that it does not answer and stops the hold music."
        ),
    )
    claude_pid: int | None = Field(
        default=None,
        description=(
            "The Claude Code process the bridge ends after a goodbye; `claude-voice.sh` sets it through "
            "`AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`. Without it, `end_session` says goodbye "
            "and leaves the session open."
        ),
    )
    activity_socket: Path = Field(
        default=DEFAULT_ACTIVITY_SOCKET,
        description=(
            "The Unix socket where `aican-activity-hook` tells the bridge whether Claude works and"
            " which agents start, act or finish; a Unix socket path holds at most 107 bytes."
        ),
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/activity.sock"},
    )
    instructions_file: Path = Field(
        default=user_config_path(APP_NAME) / "instructions.md",
        description=("What Claude is told about the channel; when the file is missing, the language's defaults apply."),
        json_schema_extra={"default": "~/.config/aican/instructions.md"},
    )
    stop_flag: Path = Field(
        default=DEFAULT_STOP_FLAG,
        description="The file whose presence makes `aican-tool-hook` refuse Claude's tools after a stop.",
        json_schema_extra={"default": "$XDG_RUNTIME_DIR/aican/stop"},
    )


class AssistantSettings(Section):
    adapter: Literal["claude_code"] = Field(
        default="claude_code",
        description="The assistant the bridge talks to; Claude Code is the only adapter.",
    )
    claude_code: ClaudeCodeSettings = Field(
        default=ClaudeCodeSettings(),
        description="The Claude Code adapter's settings.",
        json_schema_extra=_without_default,
    )


class OnnxEncoderSettings(Section):
    model: str = Field(
        default="Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        description="The Hugging Face repository of the encoder.",
    )
    file: str = Field(default="model_optimized.onnx", description="The ONNX model in that repository.")
    tokenizer: str = Field(default="tokenizer.json", description="The tokenizer in that repository.")
    revision: str = Field(
        default="faf4aa4225822f3bc6376869cb1164e8e3feedd0",
        description=(
            "The commit, branch or tag of the repository to download. Another encoder changes the cosine "
            "similarities, so the thresholds may need calibrating again (ADR-030)."
        ),
    )


class UnderstandingSettings(Section):
    adapter: Literal["onnx"] = Field(
        default="onnx",
        description=(
            "The encoder that routes the acknowledgements: an ONNX model and its tokenizer downloaded "
            "from Hugging Face, 220 MB on first start, the only adapter."
        ),
    )
    threshold: float = Field(
        default=0.6,
        description=(
            "The cosine similarity to its closest example a sentence needs to take a route; the presence "
            "route asks 0.7, and the end and stop routes 0.75, set in each language's pack. 0.6 sits "
            "above the 0.5 to 0.65 that MiniLM gives two unrelated sentences (ADR-030)."
        ),
    )
    onnx: OnnxEncoderSettings = Field(
        default=OnnxEncoderSettings(),
        description="The ONNX encoder adapter's settings.",
        json_schema_extra=_without_default,
    )


type Effort = Literal["low", "medium", "high", "xhigh", "max"]


class ClaudeCodePhrasingSettings(Section):
    model: ClaudeModel = Field(
        default="haiku",
        description="The model that writes the acknowledgements, an alias such as `haiku` or a full name.",
    )
    effort: Effort = Field(default="low", description="The effort of that model, with its thinking turned off.")
    executable: str = Field(
        default="claude",
        description=(
            "The Claude Code program, found on the `PATH` and run as it is, logged in to a Claude subscription: "
            "a session that an API key would pay for is refused, and no key or token is ever given to it."
        ),
    )
    turns: PositiveInt = Field(
        default=5,
        description=(
            "How many acknowledgements a Claude Code session writes before a spare one, already warmed by a "
            "first turn, takes over, so that what it wrote before weighs little on what it writes next."
        ),
    )
    timeout: PositiveFloat = Field(
        default=15.0,
        description="Seconds a session has to answer, its first turn included, before it is ended and replaced.",
    )
    retry: PositiveFloat = Field(
        default=30.0, description="Seconds before a session that could not start or warm up is tried again."
    )


class RouterAcknowledgementSettings(Section):
    adapter: Literal["router"] = Field(
        default="router",
        description="The sentences of the language, chosen by the routes of their meaning (ADR-010, ADR-025).",
    )


REMOVED_ACKNOWLEDGEMENT_KEYS: dict[str, str] = {
    "most_words": "acknowledgement.most_words is gone: a written sentence is said whatever its length (ADR-072)",
}


class ClaudeCodeAcknowledgementSettings(Section):
    adapter: Literal["claude_code"] = Field(
        default="claude_code",
        description=(
            "A short sentence written by a Claude model through Claude Code, asked as soon as your first "
            "words are transcribed; the router's sentence is said instead when it comes late, fails or breaks "
            "a rule of the acknowledgements (ADR-070)."
        ),
    )
    wait: NonNegativeFloat = Field(
        default=0.6,
        description=(
            "Seconds your words wait, once they are ready to reach Claude, for the written sentence to be "
            "voiced, before the router's sentence is said instead; your words reach Claude that much later "
            "at most."
        ),
    )
    routed: tuple[str, ...] = Field(
        default=("stop", "end"),
        description="The routes whose words always get the router's sentence, never a written one.",
    )
    claude_code: ClaudeCodePhrasingSettings = Field(
        default=ClaudeCodePhrasingSettings(),
        description="The Claude Code adapter's settings.",
        json_schema_extra=_without_default,
    )

    @model_validator(mode="before")
    @classmethod
    def _removed_keys_say_what_replaced_them(cls, data: object) -> object:
        return _refused_if_removed(data, REMOVED_ACKNOWLEDGEMENT_KEYS)


def _acknowledgement_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "router")


type AcknowledgementSettings = Annotated[
    Annotated[RouterAcknowledgementSettings, Tag("router")]
    | Annotated[ClaudeCodeAcknowledgementSettings, Tag("claude_code")],
    Discriminator(_acknowledgement_adapter),
]


class OpenTelemetrySettings(Section):
    directory: Path = Field(
        default=user_state_path(APP_NAME) / "telemetry",
        description=(
            "Where the traces, metrics and events are kept when no OTLP endpoint is set, in "
            "`traces.jsonl`, `metrics.jsonl` and `logs.jsonl`, each rotated at midnight like the log."
        ),
        json_schema_extra={"default": "~/.local/state/aican/telemetry"},
    )
    retention: Retention = Field(
        default=30,
        description=(
            'How many days of those files are kept, as `log_retention` does for the log; `"forever"` deletes none.'
        ),
    )


class TelemetrySettings(Section):
    adapter: Literal["opentelemetry"] = Field(
        default="opentelemetry",
        description=(
            "What records the traces, metrics and events; OpenTelemetry is the only adapter, and the "
            "standard `OTEL_*` variables choose whether it writes local files or exports over OTLP."
        ),
    )
    opentelemetry: OpenTelemetrySettings = Field(
        default=OpenTelemetrySettings(),
        description="The OpenTelemetry adapter's settings.",
        json_schema_extra=_without_default,
    )


class RecordingSection(Section):
    retention: Retention = Field(
        default=7,
        description=(
            "How many days of recordings are kept, the oldest day being deleted once a take of a later "
            'one is kept, counted as the days of the log are; `"forever"` deletes none.'
        ),
    )
    silence: PositiveFloat = Field(
        default=1.5, description="The seconds without a sound of its stream after which a take ends."
    )
    longest: PositiveFloat = Field(
        default=300.0,
        description=(
            "The most seconds a take lasts, so that a phone transmitting without pause does not make one "
            "take of a whole session, held in memory."
        ),
    )
    patience: PositiveFloat = Field(
        default=0.5,
        description=(
            "How often, in seconds, the recording checks whether a take is over while no sound comes; a "
            "take ends at most this much after its silence."
        ),
    )
    jitter: NonNegativeFloat = Field(
        default=0.06,
        description=(
            "The seconds a sound may come late and still follow the previous one in the file; a later "
            "sound is laid at its moment, the silence before it filled, so that the wandering of packets "
            "adds no clicks."
        ),
    )


class NoRecordingSettings(RecordingSection):
    adapter: Literal["none"] = Field(default="none", description="Keeps no audio, and writes nothing.")


class RecordingFilesSettings(Section):
    directory: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        default=user_state_path(APP_NAME) / "recordings",
        description=(
            "Where the takes are written, one WAV file each, in a folder per day, named after the moment "
            "the take started, to the millisecond, and its stream: `YYYY-MM-DD/HHMMSS.mmm-heard.wav` or "
            "`-played.wav`. The folders are made readable by you only."
        ),
        json_schema_extra={"default": "~/.local/state/aican/recordings"},
    )
    heard: bool = Field(
        default=True,
        description=(
            "Keeps what the bridge hears from the speaker, as it arrives, including the sounds voice "
            "detection dismisses."
        ),
    )
    played: bool = Field(
        default=True,
        description=(
            "Keeps what the bridge sends: its voice, the acknowledgements, the clips, the hold music and "
            "the tools' sound, mixed, on the same clock as what it hears."
        ),
    )


class FilesRecordingSettings(RecordingSection):
    adapter: Literal["files"] = Field(
        default="files",
        description="Keeps the audio in WAV files, one per take, a take ending after a silence.",
    )
    files: RecordingFilesSettings = Field(
        default=RecordingFilesSettings(),
        description="The files adapter's settings.",
        json_schema_extra=_without_default,
    )


def _recording_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "none")


type RecordingSettings = Annotated[
    Annotated[NoRecordingSettings, Tag("none")] | Annotated[FilesRecordingSettings, Tag("files")],
    Discriminator(_recording_adapter),
]


class DelayFollowingSettings(Section):
    adapter: Literal["pyroomacoustics", "none"] = Field(
        default="pyroomacoustics",
        description=(
            "Follows the delay of the echo by correlating what is heard with what was played, with "
            "pyroomacoustics' GCC-PHAT, which the `livekit` extra installs; `none` keeps `reference_delay`. "
            "A change needs a restart."
        ),
    )
    every: PositiveFloat = Field(default=0.25, description="The seconds between two estimates of the delay.")
    window: PositiveFloat = Field(
        default=1.0, description="The seconds of what was heard last that each estimate correlates."
    )
    longest: PositiveFloat = Field(
        default=2.0, description="The longest delay of the echo searched, in seconds, from what was played."
    )
    strength: Annotated[float, Field(gt=0.0, le=1.0)] = Field(
        default=0.15, description="The height of the correlation's peak from which an estimate is trusted."
    )
    agreement: NonNegativeFloat = Field(
        default=0.05,
        description=(
            "The seconds within which two trusted estimates in a row agree, and the delay followed moves only "
            "when they differ from it by more."
        ),
    )


class InputProcessingSection(Section):
    reference_delay: NonNegativeFloat = Field(
        default=0.5,
        description=(
            "The seconds after it was played that what the bridge plays is handed, as the reference, to the "
            "processing of what it hears; the rest of the echo's delay is left to the adapter. When the delay "
            "is followed, the delay it starts from."
        ),
    )
    follow: DelayFollowingSettings = Field(
        default=DelayFollowingSettings(),
        description="How the delay of the echo is followed as it changes.",
        json_schema_extra=_without_default,
    )
    jitter: NonNegativeFloat = Field(
        default=0.06,
        description=(
            "The seconds a sound heard or played may come late and still follow the previous one when both "
            "are laid on the bridge's clock, as the recording lays them; a later sound is laid at its moment."
        ),
    )


class NoInputProcessingSettings(InputProcessingSection):
    adapter: Literal["none"] = Field(default="none", description="Hands what is heard to voice detection as it is.")


class LiveKitSettings(Section):
    stream_delay: Annotated[float, Field(ge=0.0, le=0.5)] = Field(
        default=0.18,
        description=(
            "The seconds WebRTC is told the echo comes after the reference it is handed, up to the 0.5 "
            "it accepts; with `reference_delay`, the whole delay of the echo."
        ),
    )


class LiveKitInputProcessingSettings(InputProcessingSection):
    adapter: Literal["livekit"] = Field(
        default="livekit",
        description=(
            "Cancels the echo of what the bridge plays with WebRTC's echo canceller, through LiveKit's "
            "Python SDK, which the `livekit` extra installs."
        ),
    )
    livekit: LiveKitSettings = Field(
        default=LiveKitSettings(), description="The LiveKit adapter's settings.", json_schema_extra=_without_default
    )


def _input_processing_adapter(value: object) -> object:
    match value:
        case {"adapter": object() as adapter}:
            return adapter
        case _:
            return getattr(value, "adapter", "none")


type InputProcessingSettings = Annotated[
    Annotated[NoInputProcessingSettings, Tag("none")] | Annotated[LiveKitInputProcessingSettings, Tag("livekit")],
    Discriminator(_input_processing_adapter),
]


type Alias = Annotated[str, Field(pattern=r"^\w[\w -]*$", max_length=64)]
type BusName = Annotated[str, Field(pattern=r"^[A-Za-z_][\w-]*(\.[A-Za-z_][\w-]*)+$", max_length=255)]
type ObjectPath = Annotated[str, Field(pattern=r"^/([A-Za-z0-9_]+(/[A-Za-z0-9_]+)*)?$", max_length=255)]
type DescriptionLink = Annotated[str, Field(pattern=r"^(https://[^\s]+|/.+|~.*)$")]
type SheetSource = Literal["mcp", "dbus", "cobra", "argcomplete"]


def _a_desktop_file_id(desktop: str) -> str:
    if desktop.endswith(".desktop"):
        message = f"desktop names the entry without its suffix: {desktop.removesuffix('.desktop')!r}"
        raise ValueError(message)
    return desktop


type DesktopId = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$", max_length=255), AfterValidator(_a_desktop_file_id)
]

DEFAULT_SHEET_SOURCES: tuple[SheetSource, ...] = ("mcp", "dbus", "cobra", "argcomplete")


class McpServerSettings(Section):
    command: str = Field(description="The program of the tool's MCP server, run on stdio.")
    args: tuple[str, ...] = Field(default=(), description="Its arguments.")


class ToolSettings(Section):
    alias: Alias = Field(
        description=(
            "The name you say: letters, digits, underscores, spaces and hyphens, starting with no space "
            "or hyphen, at most 64 characters, naming one tool whatever its case."
        )
    )
    command: str | None = Field(default=None, description="The tool's program, found on the `PATH`.")
    mcp: McpServerSettings | None = Field(
        default=None, description="The tool's MCP server on stdio, as in an MCP client's configuration."
    )
    dbus: BusName | None = Field(
        default=None, description="The tool's well-known name on the session bus, such as `org.mpris.MediaPlayer2.vlc`."
    )
    dbus_path: ObjectPath | None = Field(
        default=None,
        description=(
            "The object the linked descriptions describe, such as `/org/mpris/MediaPlayer2`: a description file "
            "names its interfaces, not the path they live at. Required with `dbus_description`."
        ),
    )
    dbus_description: tuple[DescriptionLink, ...] = Field(
        default=(),
        description=(
            "D-Bus introspection files describing the application, https links or local paths; when given, the "
            "running application is never introspected, and a commit pinned in a link freezes it."
        ),
    )
    desktop: DesktopId | None = Field(
        default=None,
        description=(
            "The id of the application's desktop entry, such as `vlc`, without `.desktop`: its launch joins the "
            "command sheet."
        ),
    )
    launch: tuple[Annotated[str, Field(min_length=1)], ...] = Field(
        default=(),
        description=(
            'The program and arguments that launch the application, such as `["cvlc", "--control", "dbus"]`, '
            "instead of its desktop entry: run without a shell, followed by the paths or addresses given, and told "
            "the bridge's output in `PULSE_SINK`."
        ),
    )

    @model_validator(mode="after")
    def _a_tool_is_reached_some_way(self) -> Self:
        if self.command is None and self.mcp is None and self.dbus is None:
            message = f"tool {self.alias!r} needs a command, an mcp server or a dbus name"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_description_describes_one_object_of_a_name(self) -> Self:
        if self.dbus_description and self.dbus is None:
            message = f"tool {self.alias!r} links a dbus_description without a dbus name"
            raise ValueError(message)
        if self.dbus_description and self.dbus_path is None:
            message = f"tool {self.alias!r} links a dbus_description without its dbus_path"
            raise ValueError(message)
        if self.dbus_path is not None and not self.dbus_description:
            message = f"tool {self.alias!r} gives a dbus_path without a dbus_description"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_desktop_entry_launches_a_d_bus_application(self) -> Self:
        if self.desktop is not None and self.dbus is None:
            message = f"tool {self.alias!r} names a desktop entry without a dbus name"
            raise ValueError(message)
        return self

    @model_validator(mode="after")
    def _a_launch_command_launches_a_d_bus_application_one_way(self) -> Self:
        if self.launch and self.dbus is None:
            message = f"tool {self.alias!r} declares a launch command without a dbus name"
            raise ValueError(message)
        if self.launch and self.desktop is not None:
            message = f"tool {self.alias!r} is launched either by its desktop entry or by its launch command, not both"
            raise ValueError(message)
        return self


class McpSheetSettings(Section):
    timeout: PositiveFloat = Field(default=10.0, description="Seconds the MCP server has to start and list its tools.")


class DbusSheetSettings(Section):
    timeout: PositiveFloat = Field(
        default=5.0, description="Seconds the application on the bus has to describe itself."
    )
    largest: PositiveInt = Field(default=64, description="The most objects read from its tree.")


class CompletionSheetSettings(Section):
    timeout: PositiveFloat = Field(default=5.0, description="Seconds each completion request may take.")
    depth: Annotated[int, Field(ge=1, le=3)] = Field(
        default=2, description="How many levels of subcommands are asked for."
    )
    largest: PositiveInt = Field(default=500, description="The most commands kept.")


class CommandSheetsSettings(Section):
    directory: Annotated[Path, AfterValidator(Path.expanduser)] = Field(
        default=user_data_path(APP_NAME) / "sheets",
        description=(
            "Where one sheet per accepted tool is written, `<alias>.json`, beside "
            "`authorizations.state.json`, the choices of the terminal's authorization."
        ),
        json_schema_extra={"default": "~/.local/share/aican/sheets"},
    )
    sources: tuple[SheetSource, ...] = Field(
        default=DEFAULT_SHEET_SOURCES,
        description=(
            "The sources tried for each tool, in this order, each at most once; the first that lists a "
            "command makes the sheet, and the next ones are not tried."
        ),
    )
    mcp: McpSheetSettings = Field(
        default=McpSheetSettings(),
        description="How a tool's MCP server is asked for its sheet.",
        json_schema_extra=_without_default,
    )
    dbus: DbusSheetSettings = Field(
        default=DbusSheetSettings(),
        description="How a tool's D-Bus introspection is read.",
        json_schema_extra=_without_default,
    )
    cobra: CompletionSheetSettings = Field(
        default=CompletionSheetSettings(),
        description="How a cobra program's completion is asked.",
        json_schema_extra=_without_default,
    )
    argcomplete: CompletionSheetSettings = Field(
        default=CompletionSheetSettings(),
        description="How an argcomplete program's completion is asked.",
        json_schema_extra=_without_default,
    )

    @model_validator(mode="after")
    def _each_source_is_tried_once(self) -> Self:
        if len(set(self.sources)) != len(self.sources):
            message = "command_sheets.sources lists a source twice"
            raise ValueError(message)
        return self


class Settings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="AICAN_", env_nested_delimiter="__", extra="forbid", frozen=True
    )

    language: Language = Field(
        default=DEFAULT_LANGUAGE,
        description=(
            "The language Whisper transcribes, the default voice, the greeting, the acknowledgements and "
            "the default instructions."
        ),
    )
    transport: TransportSettings = Field(description="What carries the voice between you and the bridge.")
    speech_synthesis: SpeechSynthesisSettings = Field(
        default=SpeechSynthesisSettings(), description="What voices the replies.", json_schema_extra=_without_default
    )
    post_processing: PostProcessingSettings = Field(
        default=PostProcessingSettings(),
        description="What shapes the voice before it is played.",
        json_schema_extra=_without_default,
    )
    input_processing: InputProcessingSettings = Field(
        default=NoInputProcessingSettings(),
        description=(
            "What processes the sound heard before voice detection, handed what the bridge played as its "
            "reference: `none`, the default, or `livekit`, which cancels the echo. The recording keeps the "
            "sound as it was heard."
        ),
        json_schema_extra=_without_default,
    )
    speech_recognition: SpeechRecognitionSettings = Field(
        default=SpeechRecognitionSettings(),
        description="What transcribes your sentences.",
        json_schema_extra=_without_default,
    )
    voice_activity: VoiceActivitySettings = Field(
        default=VoiceActivitySettings(),
        description=(
            "What tells voice from noise, and the thresholds and durations of voice detection, whatever the detector."
        ),
        json_schema_extra=_without_default,
    )
    end_of_turn: EndOfTurnSettings = Field(
        default=SilenceEndOfTurnSettings(),
        description="What ends a sentence: `silence`, the default, or `smart_turn`.",
        json_schema_extra=_without_default,
    )
    echo_filter: EchoFilterSettings = Field(
        default=RapidfuzzEchoFilterSettings(),
        description=(
            "What recognises the bridge's own sentences heard back by the speaker's microphone: "
            "`rapidfuzz`, the default, or `none`."
        ),
        json_schema_extra=_without_default,
    )
    hold_music: HoldMusicSettings = Field(
        default=HoldMusicSettings(),
        description="The music played while you wait for a reply.",
        json_schema_extra=_without_default,
    )
    clips: ClipsSettings = Field(
        default=ClipsSettings(),
        description="The audio files Claude's `play` tool plays.",
        json_schema_extra=_without_default,
    )
    tool_sound: ToolSoundSettings = Field(
        default=PipeWireToolSoundSettings(),
        description=("What brings the sound of your own programs into the call: `pipewire`, the default, or `none`."),
        json_schema_extra=_without_default,
    )
    ducking: DuckingSettings = Field(
        default=DuckingSettings(),
        description=(
            "How every sound below the voice goes down while a sound of a higher priority plays or you "
            "speak, and comes back up: a clip asked, the sound of your programs and the hold music."
        ),
        json_schema_extra=_without_default,
    )
    local_control: LocalControlSettings = Field(
        default=LocalControlSettings(),
        description="How your own programs cut the bridge off or have it say a notification.",
        json_schema_extra=_without_default,
    )
    understanding: UnderstandingSettings = Field(
        default=UnderstandingSettings(),
        description="What routes the acknowledgements and detects a stop by meaning.",
        json_schema_extra=_without_default,
    )
    acknowledgement: AcknowledgementSettings = Field(
        default=RouterAcknowledgementSettings(),
        description=(
            "What says the short acknowledgement after your words: `router`, the default, or `claude_code`, "
            "which has a Claude model write it and falls back on the router."
        ),
        json_schema_extra=_without_default,
    )
    assistant: AssistantSettings = Field(
        default=AssistantSettings(),
        description="The assistant the bridge talks to.",
        json_schema_extra=_without_default,
    )
    log_file: Path = Field(
        default=DEFAULT_LOG_FILE,
        description="The bridge's log, rotated at midnight into a compressed `aican.log.YYYY-MM-DD.gz`.",
        json_schema_extra={"default": "~/.local/state/aican/log/aican.log"},
    )
    log_retention: Retention = Field(
        default=30,
        description=(
            "How many days of the log are kept, the oldest compressed day being deleted at each rotation;"
            ' `"forever"` deletes none.'
        ),
    )
    logging: dict[str, JsonValue] | None = Field(
        default=None,
        description=(
            "Where the bridge's log goes, its levels and its format, in the standard library's "
            "`dictConfig` schema. Without it, the log goes to stderr and to `log_file`."
        ),
    )
    telemetry: TelemetrySettings = Field(
        default=TelemetrySettings(),
        description="What records the traces, metrics and events.",
        json_schema_extra=_without_default,
    )
    recording: RecordingSettings = Field(
        default=NoRecordingSettings(),
        description=(
            "What keeps the audio the bridge hears and plays: `none`, the default, or `files`. Never "
            "sent to the telemetry nor to Sentry."
        ),
        json_schema_extra=_without_default,
    )
    hang_after: PositiveFloat = Field(
        default=30.0,
        description=(
            "Seconds the bridge's event loop may stay frozen before the stack of every thread is written "
            "to the `.crash` file; logged as a warning if the bridge resumes."
        ),
    )
    cache_directory: Path = Field(
        default=user_cache_path(APP_NAME),
        description=(
            "Where the voiced acknowledgements and announcements are kept between starts; once they are "
            "recorded, the clips this start did not ask for are removed; deleting it voices them again."
        ),
        json_schema_extra={"default": "~/.cache/aican"},
    )
    tools: tuple[ToolSettings, ...] = Field(
        default=(),
        description=(
            "Your tools, each a `[[tools]]` table with its `alias` and at least one way to reach it: "
            "`command`, `mcp` or `dbus`."
        ),
    )
    command_sheets: CommandSheetsSettings = Field(
        default=CommandSheetsSettings(),
        description="Where and how the command sheets of your tools are drawn up.",
        json_schema_extra=_without_default,
    )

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


def _untitled(value: JsonValue) -> JsonValue:
    match value:
        case dict():
            return {key: _untitled(item) for key, item in value.items() if key != "title"}
        case list():
            return [_untitled(item) for item in value]
        case _:
            return value


def settings_schema() -> dict[str, JsonValue]:
    untitled = cast("dict[str, JsonValue]", _untitled(cast("JsonValue", Settings.model_json_schema())))
    return {"title": f"{APP_NAME} settings", **untitled}


def default_config_file() -> Path:
    return user_config_path(APP_NAME) / "config.toml"


def read_config(config_file: Path) -> dict[str, object]:
    return tomllib.loads(config_file.read_text(encoding="utf-8")) if config_file.exists() else {}


def load_settings(config_file: Path) -> Settings:
    return Settings.model_validate(read_config(config_file))
