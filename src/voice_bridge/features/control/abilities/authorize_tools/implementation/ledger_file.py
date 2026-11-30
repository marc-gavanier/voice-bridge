import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Final

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    Choice,
    Decision,
    Signature,
    canonical,
    stored_declaration,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


JSON: Final = TypeAdapter[JsonValue](JsonValue)
DECLARATION: Final = TypeAdapter[dict[str, JsonValue]](dict[str, JsonValue])


class _Model(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)


class _Command(_Model):
    name: str
    parameters: JsonValue


class _Choice(_Model):
    decision: Decision
    declaration: dict[str, JsonValue]
    program: str | None
    commands: tuple[_Command, ...]


class _Ledger(_Model):
    tools: dict[str, _Choice]


def _command(signature: Signature) -> _Command:
    return _Command(name=signature.name, parameters=JSON.validate_json(signature.parameters))


def _stored(choice: Choice) -> _Choice:
    return _Choice(
        decision=choice.decision,
        declaration=DECLARATION.validate_json(choice.declaration),
        program=choice.program,
        commands=tuple(_command(each) for each in choice.commands),
    )


def _loaded(choice: _Choice) -> Choice:
    return Choice(
        decision=choice.decision,
        declaration=stored_declaration(choice.declaration),
        program=choice.program,
        commands=tuple(Signature(name=each.name, parameters=canonical(each.parameters)) for each in choice.commands),
    )


@dataclass(frozen=True, slots=True)
class LedgerFile:
    path: Path

    def load(self) -> Mapping[str, Choice]:
        if not self.path.exists():
            return {}
        ledger = _Ledger.model_validate_json(self.path.read_bytes())
        return {alias: _loaded(choice) for alias, choice in ledger.tools.items()}

    def save(self, choices: Mapping[str, Choice], /) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ledger = _Ledger(tools={alias: _stored(choice) for alias, choice in choices.items()})
        descriptor, draft = tempfile.mkstemp(dir=self.path.parent, prefix=".", suffix=".json")
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            _ = file.write(ledger.model_dump_json(indent=2) + "\n")
        _ = Path(draft).replace(self.path)
