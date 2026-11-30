import fcntl
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from voice_bridge.libraries.pid_file.pid_file import (
    Absent,
    Running,
    Stale,
    Taken,
    Unnamed,
    Written,
    holder,
    written,
)


@contextmanager
def locked(path: Path) -> Generator[None]:
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def test_the_pid_file_names_the_process_that_holds_it(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with written(path):
        assert holder(path) == Running(pid=os.getpid())


def test_the_pid_file_holds_the_process_id_on_a_line(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with written(path):
        assert path.read_text(encoding="utf-8") == f"{os.getpid()}\n"


def test_the_pid_file_is_written_in_a_folder_it_creates(tmp_path: Path) -> None:
    path = tmp_path / "voice-bridge" / "bridge.pid"
    with written(path) as outcome:
        assert outcome == Written(path=path)


def test_the_pid_file_is_removed_at_exit(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with written(path):
        pass
    assert not path.exists()


def test_a_pid_file_another_process_holds_is_left_to_it(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with written(path), written(path) as second:
        assert second == Taken(path=path, holder=Running(pid=os.getpid()))


def test_a_pid_file_left_to_another_process_is_not_removed(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with written(path):
        with written(path):
            pass
        assert path.exists()


def test_a_missing_pid_file_names_no_process(tmp_path: Path) -> None:
    assert holder(tmp_path / "bridge.pid") == Absent(path=tmp_path / "bridge.pid")


def test_a_pid_file_no_process_holds_is_stale(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    _ = path.write_text("4242\n", encoding="utf-8")
    assert holder(path) == Stale(path=path)


def test_a_pid_file_held_before_its_process_id_is_written_names_no_process(tmp_path: Path) -> None:
    path = tmp_path / "bridge.pid"
    with locked(path):
        assert holder(path) == Unnamed(path=path)
