from typing import TYPE_CHECKING, Final

from aican.configuration.settings import SmartTurnEndOfTurnSettings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.configuration.settings import Settings

OTLP_ENDPOINTS: Final = (
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
)


EXPORTERS: Final = ("OTEL_TRACES_EXPORTER", "OTEL_METRICS_EXPORTER", "OTEL_LOGS_EXPORTER")


def exports_telemetry(environ: Mapping[str, str]) -> bool:
    return any(environ.get(name) for name in OTLP_ENDPOINTS) or any(
        environ.get(name, "none") not in {"", "none"} for name in EXPORTERS
    )


def reports_errors(environ: Mapping[str, str]) -> bool:
    return bool(environ.get("SENTRY_DSN"))


def run_attributes(settings: Settings, *, voice: str, pace: str) -> dict[str, str | float | bool]:
    end_of_turn = settings.end_of_turn
    claude_code = settings.assistant.claude_code
    judged = (
        {"aican.hearing.turn_threshold": end_of_turn.smart_turn.turn_threshold}
        if isinstance(end_of_turn, SmartTurnEndOfTurnSettings)
        else {}
    )
    return {
        "aican.language": settings.language,
        "aican.hearing.silence": end_of_turn.silence,
        "aican.hearing.settle": end_of_turn.settle,
        "aican.hearing.smart_turn": end_of_turn.adapter == "smart_turn",
        **judged,
        "aican.whisper.model": settings.speech_recognition.faster_whisper.model,
        "aican.speech.model": settings.speech_synthesis.openai.model,
        "aican.speech.voice": voice,
        "aican.speech.speed": settings.post_processing.speed,
        "aican.speech.pace": pace,
        "aican.claude.model": claude_code.model or "default",
        "aican.claude.subagent_model": claude_code.subagent_model or "default",
    }
