from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from mcp import types
from pydantic import ValidationError

from voice_bridge.features.control.domain.action import Action, action_of
from voice_bridge.features.control.domain.calls import served

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

ACTION: Final = "voice-bridge/action"

type Accepts = Callable[[str, Mapping[str, object]], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedCommand:
    tool: types.Tool
    action: Action


def _command(tool: types.Tool) -> ServedCommand | None:
    action = action_of((tool.meta or {}).get(ACTION))
    return None if action is None or not served(action) else ServedCommand(tool=tool, action=action)


def served_commands(document: str | None, accepts: Accepts) -> tuple[ServedCommand, ...]:
    if document is None:
        return ()
    try:
        listing = types.ListToolsResult.model_validate_json(document)
    except ValidationError:
        return ()
    commands = (_command(tool) for tool in listing.tools if accepts(tool.name, tool.input_schema))
    return tuple(command for command in commands if command is not None)
