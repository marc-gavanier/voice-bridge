import logging
import logging.config
import warnings
from collections.abc import Iterator
from pathlib import Path

import pytest

from voice_bridge.configuration.log_config import (
    LoggingRefused,
    apply_logging,
    default_logging,
    kept_days,
    logging_of,
    reapply_logging,
)


def close_handlers(logger: logging.Logger) -> None:
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()


@pytest.fixture(autouse=True)
def plain_logging() -> Iterator[None]:
    yield
    logging.captureWarnings(capture=False)
    close_handlers(logging.getLogger())
    logging.config.dictConfig({"version": 1, "disable_existing_loggers": False})


def logged_to(log_file: Path, config: dict[str, object]) -> str:
    apply_logging(config)
    logging.getLogger("voice_bridge.test").info("a line to find")
    return log_file.read_text(encoding="utf-8")


def file_section(log_file: Path) -> dict[str, object]:
    return {
        "handlers": {"file": {"class": "logging.FileHandler", "filename": str(log_file)}},
        "root": {"level": "INFO", "handlers": ["file"]},
    }


def test_the_default_log_writes_to_the_log_file(tmp_path: Path) -> None:
    log_file = tmp_path / "voice-bridge.log"
    assert "INFO voice_bridge.test a line to find" in logged_to(log_file, default_logging(log_file, 30))


def test_the_default_log_is_rotated_daily_keeping_the_days_asked(tmp_path: Path) -> None:
    assert default_logging(tmp_path / "voice-bridge.log", 30)["handlers"] == {
        "stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"},
        "file": {
            "class": "voice_bridge.libraries.rotation.daily.DailyFile",
            "formatter": "plain",
            "filename": str(tmp_path / "voice-bridge.log"),
            "kept": 30,
        },
    }


def test_a_retention_in_days_keeps_as_many_days() -> None:
    assert kept_days(30) == 30


def test_a_retention_forever_deletes_no_day() -> None:
    assert kept_days("forever") == 0


def test_a_section_without_a_version_applies(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    assert "a line to find" in logged_to(log_file, file_section(log_file))


def test_a_section_keeps_the_loggers_created_before_it(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    _ = logging.getLogger("voice_bridge.early")
    apply_logging(file_section(log_file))
    logging.getLogger("voice_bridge.early").info("an early line")
    assert "an early line" in log_file.read_text(encoding="utf-8")


def test_warnings_reach_the_log(tmp_path: Path) -> None:
    log_file = tmp_path / "chosen.log"
    apply_logging(file_section(log_file))
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn("a warning to find", UserWarning, stacklevel=1)
    assert "a warning to find" in log_file.read_text(encoding="utf-8")


def test_an_invalid_section_stops_with_a_message_naming_it() -> None:
    with pytest.raises(SystemExit, match=r"^invalid \[logging\] section: "):
        apply_logging({"handlers": {"broken": {"class": "logging.NoSuchHandler"}}})


BROKEN: dict[str, object] = {"handlers": {"broken": {"class": "logging.NoSuchHandler"}}}


def test_a_reapplied_section_writes_where_it_says(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    _ = reapply_logging(file_section(tmp_path / "after.log"), running=file_section(tmp_path / "before.log"))
    logging.getLogger("voice_bridge.test").info("a line to find")
    assert "a line to find" in (tmp_path / "after.log").read_text(encoding="utf-8")


def test_a_valid_section_reapplied_is_not_refused(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    assert reapply_logging(file_section(tmp_path / "after.log"), running=file_section(tmp_path / "before.log")) is None


def reason_of(refused: LoggingRefused | None) -> str:
    return "" if refused is None else refused.reason


def test_an_invalid_section_reapplied_is_refused_with_a_message_naming_it(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    refused = reapply_logging(BROKEN, running=file_section(tmp_path / "before.log"))
    assert reason_of(refused).startswith("invalid [logging] section: ")


def test_an_invalid_section_reapplied_keeps_the_running_log(tmp_path: Path) -> None:
    apply_logging(file_section(tmp_path / "before.log"))
    _ = reapply_logging(BROKEN, running=file_section(tmp_path / "before.log"))
    logging.getLogger("voice_bridge.test").info("a line to find")
    assert "a line to find" in (tmp_path / "before.log").read_text(encoding="utf-8")


def test_without_a_section_the_default_log_is_used(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "voice-bridge.log", 30, None) == default_logging(tmp_path / "voice-bridge.log", 30)


def test_the_default_log_keeps_the_days_of_its_retention(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "voice-bridge.log", "forever", None) == default_logging(
        tmp_path / "voice-bridge.log", 0
    )


def test_a_section_replaces_the_default_log(tmp_path: Path) -> None:
    assert logging_of(tmp_path / "voice-bridge.log", 30, file_section(tmp_path / "chosen.log")) == file_section(
        tmp_path / "chosen.log"
    )
