import tomllib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, cast

from pydantic import ValidationError

from voice_bridge.configuration.settings import (
    AssistantSettings,
    EndOfTurnSettings,
    HoldMusicSettings,
    InputProcessingSettings,
    OpenAISpeechSettings,
    Settings,
    SilenceEndOfTurnSettings,
    SmartTurnEndOfTurnSettings,
    SpeechSynthesisSettings,
    TelemetrySettings,
    ToolSoundSettings,
    VoiceActivitySettings,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

ENVIRONMENT_PREFIX: Final = "VOICE_BRIDGE_"
NESTED_DELIMITER: Final = "__"
ABSENT: Final = object()


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    settings: Settings
    file: Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Overridden:
    key: str
    variable: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloaded:
    settings: Settings
    file: Mapping[str, object]
    applied: tuple[str, ...]
    restart: tuple[str, ...]
    refused: tuple[str, ...]
    overridden: tuple[Overridden, ...]


def _invalid(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in each['loc'])}: {each['msg']}"
        for each in error.errors(include_url=False, include_input=False, include_context=False)
    )


def read_settings(config_file: Path) -> Loaded | Unreadable:
    try:
        file = cast("dict[str, object]", tomllib.loads(config_file.read_text(encoding="utf-8")))
    except OSError as error:
        return Unreadable(reason=f"cannot read {config_file}: {error.strerror}")
    except tomllib.TOMLDecodeError as error:
        return Unreadable(reason=f"{config_file} is not valid TOML: {error}")
    try:
        return Loaded(settings=Settings.model_validate(file), file=file)
    except ValidationError as error:
        return Unreadable(reason=_invalid(error))


def leaves(value: object, prefix: str = "") -> dict[str, object]:
    if not isinstance(value, dict):
        return {prefix: value}
    items = cast("dict[str, object]", value).items()
    return {
        key: leaf for name, item in items for key, leaf in leaves(item, f"{prefix}.{name}" if prefix else name).items()
    }


def changed(before: Mapping[str, object], after: Mapping[str, object]) -> tuple[str, ...]:
    return tuple(
        sorted(key for key in before.keys() | after.keys() if before.get(key, ABSENT) != after.get(key, ABSENT))
    )


def _voice_activity(running: VoiceActivitySettings, loaded: VoiceActivitySettings) -> VoiceActivitySettings:
    return running.model_copy(
        update={
            "volume_threshold": loaded.volume_threshold,
            "longest": loaded.longest,
            "shortest_voice": loaded.shortest_voice,
            "preroll": loaded.preroll,
            "barge_in": loaded.barge_in,
            "barge_window": loaded.barge_window,
            "silero": running.silero.model_copy(update={"voice_probability": loaded.silero.voice_probability}),
        }
    )


def _end_of_turn(running: EndOfTurnSettings, loaded: EndOfTurnSettings) -> EndOfTurnSettings:
    match running, loaded:
        case SmartTurnEndOfTurnSettings(), SmartTurnEndOfTurnSettings():
            smart_turn = loaded.smart_turn
            return running.model_copy(
                update={
                    "silence": loaded.silence,
                    "settle": loaded.settle,
                    "smart_turn": running.smart_turn.model_copy(
                        update={
                            "short_pause": smart_turn.short_pause,
                            "unfinished_silence": smart_turn.unfinished_silence,
                            "turn_threshold": smart_turn.turn_threshold,
                        }
                    ),
                }
            )
        case SilenceEndOfTurnSettings(), SilenceEndOfTurnSettings():
            return running.model_copy(update={"silence": loaded.silence, "settle": loaded.settle})
        case _:
            return running.model_copy(update={"settle": loaded.settle})


def _tool_sound(running: ToolSoundSettings, loaded: ToolSoundSettings) -> ToolSoundSettings:
    return running.model_copy(update={"held": loaded.held})


def _first_audio_timeout(running: OpenAISpeechSettings, loaded: OpenAISpeechSettings) -> float:
    if loaded.first_audio_timeout > running.timeout:
        return running.first_audio_timeout
    return loaded.first_audio_timeout


def _speech_synthesis(running: SpeechSynthesisSettings, loaded: SpeechSynthesisSettings) -> SpeechSynthesisSettings:
    openai = running.openai.model_copy(
        update={
            "model": loaded.openai.model,
            "voice": loaded.openai.voice,
            "first_audio_timeout": _first_audio_timeout(running.openai, loaded.openai),
            "health": loaded.openai.health,
        }
    )
    return running.model_copy(update={"gain": loaded.gain, "openai": openai})


def _hold_music(running: HoldMusicSettings, loaded: HoldMusicSettings) -> HoldMusicSettings:
    return running.model_copy(
        update={
            "delay": loaded.delay,
            "volume": loaded.volume,
            "fade_in": loaded.fade_in,
            "fade_out": loaded.fade_out,
            "source": loaded.source,
        }
    )


def _input_processing(running: InputProcessingSettings, loaded: InputProcessingSettings) -> InputProcessingSettings:
    follow = loaded.follow.model_copy(update={"adapter": running.follow.adapter})
    if running.adapter == loaded.adapter:
        return loaded.model_copy(update={"follow": follow})
    return running.model_copy(
        update={"reference_delay": loaded.reference_delay, "jitter": loaded.jitter, "follow": follow}
    )


def _telemetry(running: TelemetrySettings, loaded: TelemetrySettings) -> TelemetrySettings:
    return running.model_copy(update={"opentelemetry": loaded.opentelemetry})


def _assistant(running: AssistantSettings, loaded: AssistantSettings) -> AssistantSettings:
    claude_code = running.claude_code.model_copy(update={"unanswered_after": loaded.claude_code.unanswered_after})
    return running.model_copy(update={"claude_code": claude_code})


def tuned(running: Settings, loaded: Settings) -> Settings:
    return running.model_copy(
        update={
            "voice_activity": _voice_activity(running.voice_activity, loaded.voice_activity),
            "end_of_turn": _end_of_turn(running.end_of_turn, loaded.end_of_turn),
            "echo_filter": loaded.echo_filter,
            "acknowledgement": loaded.acknowledgement,
            "input_processing": _input_processing(running.input_processing, loaded.input_processing),
            "hold_music": _hold_music(running.hold_music, loaded.hold_music),
            "tool_sound": _tool_sound(running.tool_sound, loaded.tool_sound),
            "ducking": loaded.ducking,
            "understanding": running.understanding.model_copy(update={"threshold": loaded.understanding.threshold}),
            "assistant": _assistant(running.assistant, loaded.assistant),
            "speech_synthesis": _speech_synthesis(running.speech_synthesis, loaded.speech_synthesis),
            "post_processing": loaded.post_processing,
            "clips": running.clips.model_copy(update={"volume": loaded.clips.volume}),
            "logging": loaded.logging,
            "log_retention": loaded.log_retention,
            "telemetry": _telemetry(running.telemetry, loaded.telemetry),
            "hang_after": loaded.hang_after,
            "cache_directory": loaded.cache_directory,
        }
    )


def _key_of(variable: str) -> str | None:
    if not variable.upper().startswith(ENVIRONMENT_PREFIX):
        return None
    return variable[len(ENVIRONMENT_PREFIX) :].lower().replace(NESTED_DELIMITER, ".")


def _covers(key: str, variable: str) -> bool:
    set_key = _key_of(variable)
    return set_key is not None and (key == set_key or key.startswith(f"{set_key}."))


def overridden(
    before: Mapping[str, object], after: Mapping[str, object], environ: Mapping[str, str]
) -> tuple[Overridden, ...]:
    return tuple(
        Overridden(key=key, variable=variable)
        for key in changed(leaves(before), leaves(after))
        for variable in sorted(environ)
        if _covers(key, variable)
    )


def _values(settings: Settings) -> dict[str, object]:
    return leaves(settings.model_dump())


def reloaded(*, running: Loaded, loaded: Loaded, environ: Mapping[str, str]) -> Reloaded:
    settings = tuned(running.settings, loaded.settings)
    return Reloaded(
        settings=settings,
        file=loaded.file,
        applied=changed(_values(running.settings), _values(settings)),
        restart=changed(_values(settings), _values(loaded.settings)),
        refused=(),
        overridden=overridden(running.file, loaded.file, environ),
    )


def taken(reload: Reloaded, *, running: Settings, settings: Settings) -> Reloaded:
    return replace(
        reload,
        settings=settings,
        applied=changed(_values(running), _values(settings)),
        refused=changed(_values(settings), _values(reload.settings)),
    )


def voice_changed(before: Settings, after: Settings) -> bool:
    return (before.speech_synthesis, before.post_processing, before.cache_directory) != (
        after.speech_synthesis,
        after.post_processing,
        after.cache_directory,
    )


def kept_voice(settings: Settings, *, running: Settings) -> Settings:
    return settings.model_copy(
        update={
            "speech_synthesis": running.speech_synthesis,
            "post_processing": running.post_processing,
            "cache_directory": running.cache_directory,
        }
    )


def _without_delay(settings: Settings) -> HoldMusicSettings:
    return settings.hold_music.model_copy(update={"delay": 0.0})


def hold_music_changed(before: Settings, after: Settings) -> bool:
    return _without_delay(before) != _without_delay(after)


def logging_changed(before: Settings, after: Settings) -> bool:
    return (before.logging, before.log_retention) != (after.logging, after.log_retention)


def kept_logging(settings: Settings, *, running: Settings) -> Settings:
    return settings.model_copy(update={"logging": running.logging, "log_retention": running.log_retention})
