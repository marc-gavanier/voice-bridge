from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True, kw_only=True)
class Argv:
    argv: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class McpTool:
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusMethod:
    destination: str
    path: str
    interface: str
    member: str
    signature: str
    returns: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusProperty:
    destination: str
    path: str
    interface: str
    property: str
    signature: str
    operation: Literal["get", "set"]


type Targets = Literal["file", "files", "uri", "uris"]


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopLaunch:
    entry: str
    targets: Targets | None


type Action = Argv | McpTool | DbusMethod | DbusProperty | DesktopLaunch
