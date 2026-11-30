from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.describe_tools.domain.desktop_entry import (
    Argument,
    DesktopEntry,
    FieldCode,
    MalformedExec,
    desktop_entry,
    exec_arguments,
    targets_of,
    unescaped,
)

TEXTS = st.text(min_size=1)
FILE_CODES = st.sampled_from("fFuU")
OTHER_CODES = st.sampled_from("ick")


def parsed(value: str) -> tuple[Argument, ...]:
    arguments = exec_arguments(value)
    return () if isinstance(arguments, MalformedExec) else arguments


def codes_in(value: str) -> list[FieldCode]:
    return [part for argument in parsed(value) for part in argument if isinstance(part, FieldCode)]


def escaped(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def quoted(argument: str) -> str:
    inner = "".join(f"\\{each}" if each in '"`$\\' else each for each in argument).replace("%", "%%")
    return f'"{inner}"'


def command_line(arguments: list[str]) -> str:
    return " ".join(map(quoted, arguments))


def entry_with(exec_value: str) -> str:
    return f"[Desktop Entry]\nType=Application\nName=tool\nExec={escaped(exec_value)}\n"


def one_part_each(arguments: list[str]) -> tuple[tuple[str, ...], ...]:
    return tuple((argument,) for argument in arguments)


def with_codes(others: list[str], code: str) -> str:
    return " ".join(("tool", *(f"%{each}" for each in others), f"%{code}"))


@given(st.text())
def test_a_string_escaped_is_read_back_as_it_was(value: str) -> None:
    assert unescaped(escaped(value)) == value


@given(st.lists(TEXTS, min_size=1))
def test_quoted_arguments_are_read_back_as_they_were(arguments: list[str]) -> None:
    assert exec_arguments(command_line(arguments)) == one_part_each(arguments)


@given(st.lists(TEXTS, min_size=1))
def test_a_command_line_written_in_an_entry_is_read_back(arguments: list[str]) -> None:
    assert desktop_entry(entry_with(command_line(arguments))) == DesktopEntry(
        name="tool", comment="", arguments=one_part_each(arguments), try_exec=None
    )


@given(st.lists(TEXTS, min_size=1))
def test_quoted_arguments_never_hold_a_field_code(arguments: list[str]) -> None:
    assert codes_in(command_line(arguments)) == []


@given(st.lists(OTHER_CODES), FILE_CODES)
def test_a_field_code_for_files_is_found_among_the_others(others: list[str], code: str) -> None:
    assert targets_of(parsed(with_codes(others, code))) is not None


@given(st.lists(TEXTS, min_size=1))
def test_quoted_arguments_take_no_file(arguments: list[str]) -> None:
    assert targets_of(parsed(command_line(arguments))) is None
