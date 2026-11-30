import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

from pydantic import ValidationError

from voice_bridge.configuration.settings import (
    AssistantSettings,
    EchoFilterSettings,
    EndOfTurnSettings,
    RapidfuzzEchoFilterSettings,
    Settings,
    SilenceEndOfTurnSettings,
    SmartTurnEndOfTurnSettings,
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


def _echo_filter(running: EchoFilterSettings, loaded: EchoFilterSettings) -> EchoFilterSettings:
    match running, loaded:
        case RapidfuzzEchoFilterSettings(), RapidfuzzEchoFilterSettings():
            return running.model_copy(
                update={"window": loaded.window, "fewest_words": loaded.fewest_words, "likeness": loaded.likeness}
            )
        case _:
            return running


def _tool_sound(running: ToolSoundSettings, loaded: ToolSoundSettings) -> ToolSoundSettings:
    return running.model_copy(
        update={
            "held": loaded.held,
            "lowered": loaded.lowered,
            "drop": loaded.drop,
            "fade": loaded.fade,
            "quiet": loaded.quiet,
            "rise": loaded.rise,
        }
    )


def _assistant(running: AssistantSettings, loaded: AssistantSettings) -> AssistantSettings:
    claude_code = running.claude_code.model_copy(update={"unanswered_after": loaded.claude_code.unanswered_after})
    return running.model_copy(update={"claude_code": claude_code})


def tuned(running: Settings, loaded: Settings) -> Settings:
    return running.model_copy(
        update={
            "voice_activity": _voice_activity(running.voice_activity, loaded.voice_activity),
            "end_of_turn": _end_of_turn(running.end_of_turn, loaded.end_of_turn),
            "echo_filter": _echo_filter(running.echo_filter, loaded.echo_filter),
            "hold_music": running.hold_music.model_copy(update={"delay": loaded.hold_music.delay}),
            "tool_sound": _tool_sound(running.tool_sound, loaded.tool_sound),
            "understanding": running.understanding.model_copy(update={"threshold": loaded.understanding.threshold}),
            "assistant": _assistant(running.assistant, loaded.assistant),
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
        overridden=overridden(running.file, loaded.file, environ),
    )
