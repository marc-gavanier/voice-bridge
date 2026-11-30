import re
from pathlib import Path
from typing import Final

TESTS: Final = Path(__file__).parents[1]
SOURCE: Final = TESTS.parent / "src" / "voice_bridge"
OUTSIDE_THE_SOURCE: Final = (TESTS / "architecture", TESTS / "fixtures")
TEST_FILE: Final = re.compile(r"^test_(?P<name>.+?)(_properties|_scenarios)?\.py$")
GAPS: Final = frozenset(
    {
        "configuration/test_language_ar.py",
        "configuration/test_language_de.py",
        "configuration/test_language_es.py",
        "configuration/test_language_fr.py",
        "configuration/test_language_hi.py",
        "configuration/test_language_it.py",
        "configuration/test_language_nl.py",
        "configuration/test_language_pt.py",
        "entrypoints/test_hooks.py",
        "features/hearing/abilities/transcribe/implementation/test_rapidfuzz_likeness_fr.py",
    }
)


def _test_files() -> list[str]:
    return sorted(
        str(path.relative_to(TESTS))
        for path in TESTS.rglob("test_*.py")
        if not any(path.is_relative_to(outside) for outside in OUTSIDE_THE_SOURCE)
    )


def _has_its_source(test_file: str) -> bool:
    path = Path(test_file)
    matched = TEST_FILE.match(path.name)
    return matched is not None and (SOURCE / path.parent / f"{matched['name']}.py").is_file()


def test_the_rule_finds_the_test_files() -> None:
    assert "configuration/test_settings.py" in _test_files()


def test_each_test_file_is_named_after_the_source_file_it_exercises() -> None:
    unmatched = "\n".join(test for test in _test_files() if not _has_its_source(test) and test not in GAPS)
    assert not unmatched, unmatched


def test_each_listed_gap_is_a_test_file_still_without_its_source() -> None:
    needless = "\n".join(sorted(gap for gap in GAPS if gap not in _test_files() or _has_its_source(gap)))
    assert not needless, needless
