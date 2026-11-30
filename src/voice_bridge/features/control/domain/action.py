from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Final, Literal

from voice_bridge.features.control.domain.values import is_document, is_listing, texts_of

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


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
    returns: str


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


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramLaunch:
    argv: tuple[str, ...]


type Action = Argv | McpTool | DbusMethod | DbusProperty | DesktopLaunch | ProgramLaunch


KINDS: Final[dict[type[Action], str]] = {
    Argv: "argv",
    McpTool: "mcp-tool",
    DbusMethod: "dbus-method",
    DbusProperty: "dbus-property",
    DesktopLaunch: "desktop-launch",
    ProgramLaunch: "program-launch",
}
OPERATIONS: Final = ("get", "set")
TARGETS: Final = ("file", "files", "uri", "uris")


def document_of(action: Action) -> dict[str, object]:
    return {"kind": KINDS[type(action)], **asdict(action)}


def _texts(document: Mapping[str, object], *names: str) -> dict[str, str] | None:
    texts = {name: value for name in names if isinstance(value := document.get(name), str)}
    return texts if len(texts) == len(names) else None


def _argv(document: Mapping[str, object]) -> Argv | None:
    argv = document.get("argv")
    texts = texts_of(argv) if is_listing(argv) else None
    return None if texts is None else Argv(argv=texts)


def _mcp_tool(document: Mapping[str, object]) -> McpTool | None:
    texts = _texts(document, "name")
    return None if texts is None else McpTool(**texts)


def _dbus_method(document: Mapping[str, object]) -> DbusMethod | None:
    texts = _texts(document, "destination", "path", "interface", "member", "signature", "returns")
    return None if texts is None else DbusMethod(**texts)


def _dbus_property(document: Mapping[str, object]) -> DbusProperty | None:
    texts = _texts(document, "destination", "path", "interface", "property", "signature")
    operation = document.get("operation")
    if texts is None or operation not in OPERATIONS:
        return None
    return DbusProperty(**texts, operation=operation)


def _desktop_launch(document: Mapping[str, object]) -> DesktopLaunch | None:
    texts = _texts(document, "entry")
    targets = document.get("targets")
    if texts is None or (targets is not None and targets not in TARGETS):
        return None
    return DesktopLaunch(**texts, targets=targets)


def _program_launch(document: Mapping[str, object]) -> ProgramLaunch | None:
    argv = _argv(document)
    return None if argv is None or not argv.argv else ProgramLaunch(argv=argv.argv)


READERS: Final[dict[str, Callable[[Mapping[str, object]], Action | None]]] = {
    "argv": _argv,
    "mcp-tool": _mcp_tool,
    "dbus-method": _dbus_method,
    "dbus-property": _dbus_property,
    "desktop-launch": _desktop_launch,
    "program-launch": _program_launch,
}


def action_of(document: object) -> Action | None:
    if not is_document(document):
        return None
    kind = document.get("kind")
    reader = READERS.get(kind) if isinstance(kind, str) else None
    return None if reader is None else reader(document)
