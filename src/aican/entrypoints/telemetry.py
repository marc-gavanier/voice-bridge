import logging
import os
from dataclasses import dataclass
from importlib.util import find_spec
from typing import TYPE_CHECKING, Final

from aican.configuration.settings import APP_NAME
from aican.configuration.telemetry import exports_telemetry, reports_errors
from aican.libraries.rotation.daily import DailyFile
from aican.libraries.rotation.text import RotatingText

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from sentry_sdk.transport import Transport

    from aican.features.conversation.abilities.hold_conversation.domain.ports import Telemetry

logger = logging.getLogger(__name__)

TELEMETRY_FILES: Final = ("traces.jsonl", "metrics.jsonl", "logs.jsonl")


@dataclass(frozen=True, slots=True, kw_only=True)
class ChosenTelemetry:
    telemetry: Telemetry
    close: Callable[[], None]


def _left_running() -> None:
    return None


def chosen_telemetry(
    clock: Callable[[], float], directory: Path, kept: int, attributes: Mapping[str, str | float | bool]
) -> ChosenTelemetry:
    from aican.features.conversation.abilities.hold_conversation.implementation.open_telemetry import (
        OpenTelemetry,
        writing_to,
    )

    if exports_telemetry(os.environ):
        adapter = OpenTelemetry.from_globals(clock)
        logger.info("telemetry exported over OTLP")
        return ChosenTelemetry(telemetry=adapter, close=_left_running)
    directory.mkdir(parents=True, exist_ok=True)
    traces, measures, logs = (RotatingText(DailyFile(directory / name, kept=kept)) for name in TELEMETRY_FILES)
    tracers, meters, loggers = writing_to(traces, measures, logs, {"service.name": APP_NAME, **attributes})

    def close() -> None:
        tracers.shutdown()
        meters.shutdown()
        loggers.shutdown()
        for file in (traces, measures, logs):
            file.close()

    adapter = OpenTelemetry.from_providers(tracers, meters, loggers, clock)
    logger.info("telemetry written to %s", directory)
    return ChosenTelemetry(telemetry=adapter, close=close)


def report_errors(transport: Transport | None = None) -> bool:
    if not reports_errors(os.environ) or find_spec("sentry_sdk") is None:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration

    _ = sentry_sdk.init(
        max_breadcrumbs=0,
        data_collection={"stack_frame_variables": False},
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
        transport=transport,
    )
    logger.info("errors reported to Sentry")
    return True
