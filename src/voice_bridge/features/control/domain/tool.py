from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class McpServer:
    command: str
    args: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    alias: str
    command: str | None = None
    mcp: McpServer | None = None
    dbus: str | None = None
    dbus_path: str | None = None
    dbus_description: tuple[str, ...] = ()
    desktop: str | None = None
