from typing import Final

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.desktop_entry import (
    FILES,
    URIS,
    Argument,
    DesktopEntry,
    FieldCode,
    MalformedExec,
    desktop_entry,
    exec_arguments,
    group_entries,
    launch_command,
    targets_of,
    unescaped,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, NO_INPUT, Command
from voice_bridge.features.control.domain.action import DesktopLaunch

VLC: Final = """[Desktop Entry]
Version=1.0
Name=VLC media player
Name[fr]=Lecteur multimédia VLC
Comment=Read, capture, broadcast your multimedia streams
Exec=/usr/bin/vlc --started-from-file %U
TryExec=/usr/bin/vlc
Type=Application

[Desktop Action play]
Name=Play
Exec=/usr/bin/vlc --play %U
"""


def parsed(value: str) -> tuple[Argument, ...]:
    arguments = exec_arguments(value)
    return () if isinstance(arguments, MalformedExec) else arguments


def entry_of(*lines: str) -> str:
    return "\n".join(("[Desktop Entry]", "Type=Application", *lines, ""))


def test_a_desktop_entry_gives_its_name_its_comment_its_command_line_and_its_program() -> None:
    assert desktop_entry(VLC) == DesktopEntry(
        name="VLC media player",
        comment="Read, capture, broadcast your multimedia streams",
        arguments=(("/usr/bin/vlc",), ("--started-from-file",), (FieldCode(code="U"),)),
        try_exec="/usr/bin/vlc",
    )


def test_the_keys_of_another_group_are_not_read() -> None:
    assert group_entries("[Desktop Action play]\nName=Play\n[Desktop Entry]\nType=Application\n") == {
        "Type": "Application"
    }


def test_the_group_ends_at_the_next_group() -> None:
    assert "Exec" not in group_entries("[Desktop Entry]\nName=VLC\n[Desktop Action play]\nExec=vlc\n")


def test_no_desktop_entry_group_gives_no_key() -> None:
    assert group_entries("Name=VLC\nExec=vlc\n") == {}


def test_the_first_of_two_same_keys_is_kept() -> None:
    assert group_entries(entry_of("Name=first", "Name=second"))["Name"] == "first"


def test_spaces_around_the_equals_sign_are_ignored() -> None:
    assert group_entries(entry_of("Name = VLC"))["Name"] == "VLC"


def test_comments_and_localized_keys_are_not_keys() -> None:
    assert group_entries(entry_of("# Name=comment", "Name[fr]=VLC")) == {"Type": "Application"}


def test_a_string_has_its_escapes_replaced() -> None:
    assert unescaped(r"a\sb\nc\td\re\\f") == "a b\nc\td\re\\f"


def test_an_unknown_escape_is_kept_as_it_is() -> None:
    assert unescaped(r"a\qb\;c\\") == r"a\qb\;c" + "\\"


def test_a_backslash_at_the_end_is_kept() -> None:
    assert unescaped("a\\") == "a\\"


def test_an_entry_that_is_not_an_application_is_not_launched() -> None:
    assert desktop_entry("[Desktop Entry]\nType=Link\nName=Site\nExec=vlc\n") is None


def test_an_entry_marked_hidden_counts_as_deleted() -> None:
    assert desktop_entry(entry_of("Name=VLC", "Exec=vlc", "Hidden=true")) is None


def test_an_entry_without_a_name_is_not_launched() -> None:
    assert desktop_entry(entry_of("Exec=vlc")) is None


def test_an_entry_without_a_command_line_is_not_launched() -> None:
    assert desktop_entry(entry_of("Name=VLC")) is None


def test_an_entry_whose_command_line_is_malformed_is_not_launched() -> None:
    assert desktop_entry(entry_of("Name=VLC", 'Exec="vlc')) is None


def test_an_entry_without_a_comment_has_an_empty_one() -> None:
    assert desktop_entry(entry_of("Name=VLC", "Exec=vlc")) == DesktopEntry(
        name="VLC", comment="", arguments=(("vlc",),), try_exec=None
    )


def test_the_name_and_the_program_have_their_escapes_replaced() -> None:
    assert desktop_entry(entry_of(r"Name=VLC\sPlayer", r"Exec=vlc", r"TryExec=/opt/my\sapps/vlc")) == DesktopEntry(
        name="VLC Player", comment="", arguments=(("vlc",),), try_exec="/opt/my apps/vlc"
    )


def test_arguments_are_separated_by_spaces() -> None:
    assert exec_arguments(" vlc  --play ") == (("vlc",), ("--play",))


def test_a_quoted_argument_keeps_its_spaces() -> None:
    assert exec_arguments('vlc "my file"') == (("vlc",), ("my file",))


def test_a_quoted_argument_takes_its_escaped_characters() -> None:
    assert exec_arguments(r'vlc "a\"b\`c\$d\\e"') == (("vlc",), ('a"b`c$d\\e',))


def test_an_empty_quoted_argument_is_an_argument() -> None:
    assert exec_arguments('vlc ""') == (("vlc",), ())


def test_quoted_and_unquoted_pieces_make_one_argument() -> None:
    assert exec_arguments('vlc --file="my file"') == (("vlc",), ("--file=my file",))


def test_text_after_a_field_code_joins_the_quoted_text_that_follows() -> None:
    assert exec_arguments('vlc --x=%Ub"c"') == (("vlc",), ("--x=", FieldCode(code="U"), "bc"))


def test_a_double_percent_is_a_percent() -> None:
    assert exec_arguments('vlc 100%% "50%%"') == (("vlc",), ("100%",), ("50%",))


def test_a_field_code_may_sit_inside_an_argument() -> None:
    assert exec_arguments("vlc --uri=%u") == (("vlc",), ("--uri=", FieldCode(code="u")))


def test_a_deprecated_field_code_is_removed() -> None:
    assert exec_arguments("vlc %d --x%m") == (("vlc",), ("--x",))


@pytest.mark.parametrize(
    "value", [r'vlc "%\$%"', 'vlc "open', r'vlc "a\qb"', 'vlc "%U"', "vlc %z", "vlc %", 'vlc "100%"', 'vlc "a\\']
)
def test_a_malformed_command_line_is_refused(value: str) -> None:
    assert exec_arguments(value) == MalformedExec(value=value)


@pytest.mark.parametrize(("code", "targets"), [("f", "file"), ("F", "files"), ("u", "uri"), ("U", "uris")])
def test_the_field_code_tells_what_the_application_takes(code: str, targets: str) -> None:
    assert targets_of(parsed(f"vlc %i --play %{code}")) == targets


def test_an_application_without_a_field_code_for_files_takes_none() -> None:
    assert targets_of(parsed("vlc %i %c %k")) is None


def test_the_first_field_code_for_files_tells_what_the_application_takes() -> None:
    assert targets_of(parsed("vlc %U %f")) == "uris"


def player(*arguments: Argument) -> DesktopEntry:
    return DesktopEntry(name="VLC media player", comment="Read your streams", arguments=arguments, try_exec=None)


ENTRY_PATH: Final = "/usr/share/applications/vlc.desktop"


def test_an_application_without_files_is_launched_with_nothing() -> None:
    assert launch_command(player(("vlc",)), ENTRY_PATH) == Command(
        name="launch",
        title="Launch VLC media player",
        description="Read your streams",
        action=DesktopLaunch(entry=ENTRY_PATH, targets=None),
        input_schema=NO_INPUT,
        hints=NO_HINTS,
    )


def test_an_application_taking_addresses_is_launched_with_any_number_of_them() -> None:
    assert launch_command(player(("vlc",), (FieldCode(code="U"),)), ENTRY_PATH).input_schema == {
        "type": "object",
        "properties": {"targets": {"type": "array", "items": {"type": "string"}, "description": URIS}},
        "additionalProperties": False,
    }


def test_an_application_taking_one_file_is_launched_with_at_most_one() -> None:
    assert launch_command(player(("vlc",), (FieldCode(code="f"),)), ENTRY_PATH).input_schema == {
        "type": "object",
        "properties": {"targets": {"type": "array", "items": {"type": "string"}, "maxItems": 1, "description": FILES}},
        "additionalProperties": False,
    }


def test_the_launch_remembers_what_the_application_takes() -> None:
    assert launch_command(player(("vlc",), (FieldCode(code="u"),)), ENTRY_PATH).action == DesktopLaunch(
        entry=ENTRY_PATH, targets="uri"
    )
