import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, NO_INPUT, Command
from voice_bridge.features.control.domain.action import Argv

if TYPE_CHECKING:
    from collections.abc import Sequence

ELF: Final = b"\x7fELF"
COBRA_MARKS: Final = (b"github.com/spf13/cobra", b"__complete")
COBRA_DIRECTIVE: Final = re.compile(r":(\d+)")
COBRA_ERROR: Final = 1
COBRA_BUILT_INS: Final = frozenset({"help", "completion"})
COBRA_ACTIVE_HELP: Final = "_activeHelp_"
ARGCOMPLETE_MARK: Final = b"PYTHON_ARGCOMPLETE_OK"
ARGCOMPLETE_HEAD: Final = 1024
SHEBANG: Final = re.compile(rb"#![ \t]*(/\S*/python[\d.]*)(?:\s|$)")
CONSOLE_SCRIPT: Final = re.compile(r"^from ([A-Za-z_][\w.]*) import ([A-Za-z_]\w*)$", re.MULTILINE)


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    word: str
    description: str


def _candidate(line: str) -> Candidate:
    word, _, description = line.partition("\t")
    return Candidate(word=word, description=description.strip())


def _is_command(candidate: Candidate) -> bool:
    return bool(candidate.word) and not candidate.word.startswith("-")


def speaks_cobra(content: bytes) -> bool:
    return content.startswith(ELF) and all(mark in content for mark in COBRA_MARKS)


def cobra_argv(executable: str, words: Sequence[str]) -> tuple[str, ...]:
    return (executable, "__complete", *words, "")


def cobra_candidates(output: str) -> tuple[Candidate, ...] | None:
    lines = output.splitlines()
    directive = COBRA_DIRECTIVE.fullmatch(lines[-1]) if lines else None
    if directive is None or int(directive[1]) & COBRA_ERROR:
        return None
    candidates = (_candidate(line) for line in lines[:-1] if not line.startswith(COBRA_ACTIVE_HELP))
    return tuple(each for each in candidates if _is_command(each) and each.word not in COBRA_BUILT_INS)


def python_interpreter(head: bytes) -> str | None:
    shebang = SHEBANG.match(head)
    return None if shebang is None else shebang[1].decode(errors="replace")


def argcomplete_marked(head: bytes) -> bool:
    return ARGCOMPLETE_MARK in head[:ARGCOMPLETE_HEAD]


def console_script_module(script: str) -> str | None:
    entry = CONSOLE_SCRIPT.search(script)
    if entry is None or f"sys.exit({entry[2]}())" not in script:
        return None
    return entry[1]


def module_files(module: str) -> tuple[str, str]:
    path = module.replace(".", "/")
    return f"{path}.py", f"{path}/__init__.py"


def argcomplete_line(program: str, words: Sequence[str]) -> str:
    return " ".join((program, *words, ""))


def argcomplete_environment(line: str, output: str) -> dict[str, str]:
    return {
        "_ARGCOMPLETE": "1",
        "_ARGCOMPLETE_SHELL": "fish",
        "_ARGCOMPLETE_IFS": "\n",
        "_ARGCOMPLETE_DFS": "\t",
        "_ARGCOMPLETE_SUPPRESS_SPACE": "1",
        "_ARGCOMPLETE_STDOUT_FILENAME": output,
        "COMP_LINE": line,
        "COMP_POINT": str(len(line)),
    }


def argcomplete_candidates(output: str) -> tuple[Candidate, ...]:
    return tuple(each for each in map(_candidate, output.split("\n")) if _is_command(each))


def cli_command(executable: str, words: Sequence[str], description: str) -> Command:
    return Command(
        name=".".join(words),
        title=" ".join(words),
        description=description,
        action=Argv(argv=(executable, *words)),
        input_schema=NO_INPUT,
        hints=NO_HINTS,
    )
