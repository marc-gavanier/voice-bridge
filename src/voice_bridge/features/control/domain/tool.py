from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class McpServer:
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    alias: str
    command: str | None
    mcp: McpServer | None
    dbus: str | None
    dbus_path: str | None
    dbus_description: tuple[str, ...]
    desktop: str | None
    launch: tuple[str, ...]
