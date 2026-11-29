import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.control.abilities.describe_tools.domain.completion import (
    ARGCOMPLETE_HEAD,
    Candidate,
    argcomplete_candidates,
    argcomplete_environment,
    argcomplete_line,
    argcomplete_marked,
    cli_command,
    console_script_module,
    module_files,
    python_interpreter,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, failed, listed
from voice_bridge.features.control.abilities.describe_tools.implementation.command_line import located, walk
from voice_bridge.features.control.abilities.describe_tools.implementation.probe import probe

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.tool import Tool

SOURCE: Final = "argcomplete"
LARGEST_SCRIPT: Final = 1 << 16
SITES: Final = ("lib/python3*/site-packages", "lib/python3/dist-packages")


def _head(path: Path) -> bytes:
    with path.open("rb") as file:
        return file.read(ARGCOMPLETE_HEAD)


def _module_marked(interpreter: str, script: bytes) -> bool:
    module = console_script_module(script.decode(errors="replace"))
    if module is None:
        return False
    prefix = Path(interpreter).parent.parent
    candidates = (
        site / name for pattern in SITES for site in sorted(prefix.glob(pattern)) for name in module_files(module)
    )
    return any(candidate.is_file() and argcomplete_marked(_head(candidate)) for candidate in candidates)


def _refusal(script: bytes) -> str | None:
    interpreter = python_interpreter(script)
    if interpreter is None:
        return "not a python script"
    if not (argcomplete_marked(script) or _module_marked(interpreter, script)):
        return "not marked for argcomplete"
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Argcomplete:
    timeout: float
    depth: int
    largest: int

    async def commands(self, tool: Tool, /) -> Attempt:
        found = located(tool.command, LARGEST_SCRIPT)
        if isinstance(found, str):
            return failed(SOURCE, found)
        path, script = found
        refusal = _refusal(script)
        if refusal is not None:
            return failed(SOURCE, refusal)
        program = str(path)

        async def ask(words: tuple[str, ...]) -> tuple[Candidate, ...] | None:
            with tempfile.TemporaryDirectory(prefix="voice-bridge-argcomplete-") as directory:
                output = Path(directory) / "answer"
                environment = argcomplete_environment(argcomplete_line(path.name, words), str(output))
                answer = None
                with anyio.move_on_after(self.timeout):
                    answer = await probe([program], environment=environment)
                if answer is None or not output.is_file():
                    return None
                return argcomplete_candidates(output.read_text(encoding="utf-8", errors="replace"))

        entries = await walk(ask, depth=self.depth, largest=self.largest)
        if entries is None:
            return failed(SOURCE, "no completion answer")
        return listed(SOURCE, (cli_command(program, entry.words, entry.description) for entry in entries))
