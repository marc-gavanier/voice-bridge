from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class StopFile:
    path: Path

    def hoist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()

    def lower(self) -> bool:
        if not self.path.exists():
            return False
        self.path.unlink()
        return True
