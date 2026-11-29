import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from voice_bridge.features.control.domain.tool import Tool


def _digest(command: str) -> str | None:
    found = shutil.which(command)
    if found is None:
        return None
    with Path(found).resolve().open("rb") as file:
        return f"sha256:{hashlib.file_digest(file, 'sha256').hexdigest()}"


@dataclass(frozen=True, slots=True)
class ProgramFiles:
    def fingerprint(self, tool: Tool, /) -> str | None:
        programs = {"command": tool.command, "mcp": None if tool.mcp is None else tool.mcp.command}
        digests = {name: _digest(command) for name, command in programs.items() if command is not None}
        found = [f"{name}={digest}" for name, digest in digests.items() if digest is not None]
        return ";".join(found) or None
