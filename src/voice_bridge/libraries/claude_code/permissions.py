import re
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

SERVER_PREFIX: Final = "tool-"
NAMEABLE_COMMAND: Final = re.compile(r"[\w./+-]+")

type McpServers = dict[str, dict[str, dict[str, str | list[str]]]]


def _server_name(alias: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", alias.casefold()).strip("-")
    if not slug:
        message = f"the tool {alias!r} gives no MCP server name: use letters or digits"
        raise ValueError(message)
    return f"{SERVER_PREFIX}{slug}"


def server_names(aliases: Iterable[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    owners: dict[str, str] = {}
    for alias in aliases:
        name = _server_name(alias)
        if name in owners:
            message = f"the tools {owners[name]!r} and {alias!r} would share the MCP server {name}"
            raise ValueError(message)
        owners[name] = alias
        names[alias] = name
    return names


def allow_rules(*, servers: Iterable[str], commands: Iterable[str]) -> list[str]:
    nameable = [command for command in commands if NAMEABLE_COMMAND.fullmatch(command)]
    return [
        *(f"mcp__{server}" for server in servers),
        *(rule for command in nameable for rule in (f"Bash({command})", f"Bash({command} *)")),
    ]


def permission_settings(rules: Sequence[str]) -> dict[str, dict[str, list[str]]]:
    return {"permissions": {"allow": list(rules)}}


def mcp_servers(servers: Mapping[str, tuple[str, Sequence[str]]]) -> McpServers:
    return {
        "mcpServers": {
            name: {"type": "stdio", "command": command, "args": list(args)} for name, (command, args) in servers.items()
        }
    }


def served_by(tool: str, servers: frozenset[str]) -> bool:
    return any(tool.startswith(f"mcp__{server}__") for server in servers)
