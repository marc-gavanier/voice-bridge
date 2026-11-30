import os
import signal
import sys
from argparse import ArgumentParser
from typing import TYPE_CHECKING, Final, assert_never

from platformdirs import user_runtime_path

from voice_bridge.configuration.settings import APP_NAME
from voice_bridge.libraries.pid_file.pid_file import Absent, Running, Stale, Unnamed, holder

if TYPE_CHECKING:
    from pathlib import Path

PID_FILE: Final = user_runtime_path(APP_NAME) / "bridge.pid"


def main(arguments: list[str] | None = None, *, pid_file: Path = PID_FILE) -> None:
    parser = ArgumentParser(
        description=f"Ask the running bridge to reload its settings, sending SIGHUP to the process {pid_file} names."
    )
    _ = parser.parse_args(arguments)
    found = holder(pid_file)
    match found:
        case Running(pid=pid):
            os.kill(pid, signal.SIGHUP)
            _ = sys.stdout.write(
                f"asked the bridge, process {pid}, to reload its settings; its log says what changed\n"
            )
        case Absent(path=path):
            message = f"no bridge runs: no PID file at {path}"
            raise SystemExit(message)
        case Stale(path=path):
            message = f"no bridge runs: {path} was left by a bridge that has ended"
            raise SystemExit(message)
        case Unnamed():
            message = "the bridge is still starting: try again in a moment"
            raise SystemExit(message)
        case _:
            assert_never(found)
