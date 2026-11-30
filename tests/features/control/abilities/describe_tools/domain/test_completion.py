import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.completion import (
    Candidate,
    argcomplete_candidates,
    argcomplete_environment,
    argcomplete_line,
    argcomplete_marked,
    cli_command,
    cobra_argv,
    cobra_candidates,
    console_script_module,
    module_files,
    python_interpreter,
    speaks_cobra,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, NO_INPUT, Command
from voice_bridge.features.control.domain.action import Argv

GH_ROOT = (
    "alias\tCreate command shortcuts\n"
    "completion\tGenerate shell completion scripts\n"
    "help\tHelp about any command\n"
    "pr\tManage pull requests\n"
    ":4\n"
)
PIP_WRAPPER = (
    "#!/home/me/.local/share/pipx/venvs/pipx/bin/python\n"
    "import re\n"
    "import sys\n"
    "from pipx.main import cli\n"
    "if __name__ == '__main__':\n"
    "    sys.argv[0] = re.sub(r'(-script\\.pyw|\\.exe)?$', '', sys.argv[0])\n"
    "    sys.exit(cli())\n"
)


def test_a_go_binary_built_with_cobra_speaks_cobra() -> None:
    assert speaks_cobra(b"\x7fELF....github.com/spf13/cobra....__complete....")


def test_a_script_quoting_cobra_is_not_a_cobra_binary() -> None:
    assert not speaks_cobra(b"#!/bin/sh\n# github.com/spf13/cobra __complete\n")


def test_a_binary_without_the_completion_command_does_not_speak_cobra() -> None:
    assert not speaks_cobra(b"\x7fELF....github.com/spf13/cobra....")


def test_a_binary_without_cobra_does_not_speak_cobra() -> None:
    assert not speaks_cobra(b"\x7fELF....__complete....")


def test_cobra_is_asked_for_what_follows_the_words_given() -> None:
    assert cobra_argv("/usr/bin/gh", ("pr",)) == ("/usr/bin/gh", "__complete", "pr", "")


def test_cobra_lists_its_subcommands_with_their_descriptions() -> None:
    assert cobra_candidates(GH_ROOT) == (
        Candidate(word="alias", description="Create command shortcuts"),
        Candidate(word="pr", description="Manage pull requests"),
    )


def test_a_subcommand_may_come_without_a_description() -> None:
    assert cobra_candidates("start\n:4\n") == (Candidate(word="start", description=""),)


def test_cobra_flags_and_active_help_are_not_commands() -> None:
    assert cobra_candidates("--repo\tSelect a repository\n_activeHelp_ Give a title\n\nstart\n:0\n") == (
        Candidate(word="start", description=""),
    )


def test_an_answer_without_a_directive_is_not_cobra() -> None:
    assert cobra_candidates("start\nstop\n") is None


def test_an_empty_answer_is_not_cobra() -> None:
    assert cobra_candidates("") is None


def test_a_directive_must_be_a_whole_line_of_digits() -> None:
    assert cobra_candidates("start\n:4 done\n") is None


def test_an_error_directive_lists_nothing() -> None:
    assert cobra_candidates("start\n:5\n") is None


def test_a_directive_without_the_error_bit_lists_the_commands() -> None:
    assert cobra_candidates("start\n:6\n") == (Candidate(word="start", description=""),)


@pytest.mark.parametrize(
    ("head", "interpreter"),
    [
        (b"#!/usr/bin/python3\nimport sys\n", "/usr/bin/python3"),
        (b"#!/opt/venv/bin/python3.14 -I\n", "/opt/venv/bin/python3.14"),
        (b"#! /opt/venv/bin/python", "/opt/venv/bin/python"),
    ],
)
def test_a_python_script_names_its_interpreter(head: bytes, interpreter: str) -> None:
    assert python_interpreter(head) == interpreter


def test_an_interpreter_path_not_in_utf_8_is_named_with_its_unknown_bytes_replaced() -> None:
    assert python_interpreter(b"#!/opt/caf\xe9/bin/python3\n") == "/opt/caf\ufffd/bin/python3"


@pytest.mark.parametrize(
    "head",
    [
        b"#!/usr/bin/env python3\n",
        b"#!/bin/sh\n",
        b"#!/usr/bin/pythonista\n",
        b"\x7fELF",
        b"import sys\n#!/usr/bin/python3\n",
        b"#!python3\n",
        b"#!\n/usr/bin/python3\n",
    ],
)
def test_a_script_without_an_absolute_python_interpreter_names_none(head: bytes) -> None:
    assert python_interpreter(head) is None


def test_the_argcomplete_mark_is_found_in_the_first_1024_bytes() -> None:
    assert argcomplete_marked(b"#" * 1003 + b"PYTHON_ARGCOMPLETE_OK")


def test_the_argcomplete_mark_past_1024_bytes_does_not_count() -> None:
    assert not argcomplete_marked(b"#" * 1004 + b"PYTHON_ARGCOMPLETE_OK")


def test_a_script_without_the_mark_is_not_marked() -> None:
    assert not argcomplete_marked(b"#!/usr/bin/python3\nimport argcomplete\n")


def test_a_console_script_names_the_module_it_runs() -> None:
    assert console_script_module(PIP_WRAPPER) == "pipx.main"


def test_a_script_importing_a_function_it_does_not_exit_with_is_not_a_console_script() -> None:
    assert console_script_module("from pipx.main import cli\nsys.exit(other())\n") is None


def test_a_script_without_an_import_is_not_a_console_script() -> None:
    assert console_script_module("sys.exit(cli())\n") is None


def test_an_import_inside_a_line_is_not_the_entry_of_a_console_script() -> None:
    assert console_script_module("x = 1; from pipx.main import cli\nsys.exit(cli())\n") is None


def test_a_module_lives_in_its_file_or_in_its_package() -> None:
    assert module_files("pipx.main") == ("pipx/main.py", "pipx/main/__init__.py")


def test_argcomplete_completes_after_the_words_given() -> None:
    assert argcomplete_line("pipx", ("install",)) == "pipx install "


def test_argcomplete_is_asked_for_the_end_of_the_line_into_a_file() -> None:
    assert argcomplete_environment("pipx ", "answer-file") == {
        "_ARGCOMPLETE": "1",
        "_ARGCOMPLETE_SHELL": "fish",
        "_ARGCOMPLETE_IFS": "\n",
        "_ARGCOMPLETE_DFS": "\t",
        "_ARGCOMPLETE_SUPPRESS_SPACE": "1",
        "_ARGCOMPLETE_STDOUT_FILENAME": "answer-file",
        "COMP_LINE": "pipx ",
        "COMP_POINT": "5",
    }


def test_argcomplete_lists_subcommands_but_not_options() -> None:
    assert argcomplete_candidates("install\tInstall a package\n--verbose\tSay more\nlist\t\n") == (
        Candidate(word="install", description="Install a package"),
        Candidate(word="list", description=""),
    )


def test_an_empty_argcomplete_answer_lists_nothing() -> None:
    assert argcomplete_candidates("") == ()


def test_a_command_line_command_runs_its_words_after_the_executable() -> None:
    assert cli_command("/usr/bin/gh", ("pr", "create"), "Create a pull request") == Command(
        name="pr.create",
        title="pr create",
        description="Create a pull request",
        action=Argv(argv=("/usr/bin/gh", "pr", "create")),
        input_schema=NO_INPUT,
        hints=NO_HINTS,
    )
