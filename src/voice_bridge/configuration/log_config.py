import logging
import logging.config
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from voice_bridge.configuration.settings import Retention

LOG_FORMAT: Final = "%(asctime)s %(levelname)s %(name)s %(message)s"


def kept_days(retention: Retention) -> int:
    return 0 if retention == "forever" else retention


def default_logging(log_file: Path, kept: int) -> dict[str, object]:
    return {
        "formatters": {"plain": {"format": LOG_FORMAT}},
        "handlers": {
            "stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"},
            "file": {
                "class": "voice_bridge.libraries.rotation.daily.DailyFile",
                "formatter": "plain",
                "filename": str(log_file),
                "kept": kept,
            },
        },
        "root": {"level": "INFO", "handlers": ["stderr", "file"]},
    }


def logging_of(log_file: Path, retention: Retention, section: Mapping[str, object] | None) -> Mapping[str, object]:
    return default_logging(log_file, kept_days(retention)) if section is None else section


@dataclass(frozen=True, slots=True, kw_only=True)
class LoggingRefused:
    reason: str


def _configured(config: Mapping[str, object]) -> LoggingRefused | None:
    try:
        logging.config.dictConfig({"version": 1, "disable_existing_loggers": False, **config})
    except ValueError as error:
        return LoggingRefused(reason=f"invalid [logging] section: {error}")
    logging.captureWarnings(capture=True)
    return None


def apply_logging(config: Mapping[str, object]) -> None:
    refused = _configured(config)
    if refused is not None:
        raise SystemExit(refused.reason)


def reapply_logging(config: Mapping[str, object], *, running: Mapping[str, object]) -> LoggingRefused | None:
    refused = _configured(config)
    if refused is not None:
        _ = _configured(running)
    return refused
