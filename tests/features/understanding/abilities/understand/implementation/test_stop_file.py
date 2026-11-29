from pathlib import Path

from voice_bridge.features.understanding.abilities.understand.domain.ports import Flag
from voice_bridge.features.understanding.abilities.understand.implementation.stop_file import StopFile


def hoisted(path: Path) -> Path:
    flag: Flag = StopFile(path)
    flag.hoist()
    return path


def test_a_hoisted_flag_is_a_file_in_a_folder_made_for_it(tmp_path: Path) -> None:
    assert hoisted(tmp_path / "runtime" / "stop").exists()


def test_a_flag_hoisted_twice_stays_up(tmp_path: Path) -> None:
    assert hoisted(hoisted(tmp_path / "stop")).exists()


def test_a_lowered_flag_leaves_no_file(tmp_path: Path) -> None:
    flag = StopFile(hoisted(tmp_path / "stop"))
    _ = flag.lower()
    assert not flag.path.exists()


def test_lowering_a_flag_that_was_up_says_so(tmp_path: Path) -> None:
    assert StopFile(hoisted(tmp_path / "stop")).lower()


def test_lowering_a_flag_that_was_down_says_so(tmp_path: Path) -> None:
    assert not StopFile(tmp_path / "stop").lower()
