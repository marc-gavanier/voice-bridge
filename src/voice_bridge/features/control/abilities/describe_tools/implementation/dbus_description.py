import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final
from xml.etree import ElementTree as ET

from dbus_fast import DBusFastError, introspection

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_commands import (
    Argument,
    DbusObject,
    Interface,
    Method,
    Property,
    dbus_commands,
)
from voice_bridge.features.control.abilities.describe_tools.domain.desktop_entry import desktop_entry, launch_command
from voice_bridge.features.control.abilities.describe_tools.domain.program_launch import program_launch_command
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Attempt, Command, failed, listed
from voice_bridge.features.control.domain.documents import Unreadable

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.ports import CommandSource, Documents
    from voice_bridge.features.control.domain.tool import Tool

SOURCE: Final = "dbus-description"
DOCSTRING: Final = "docstring"

type Docstrings = dict[tuple[str, str], str]


class UnreadableDescriptionError(ValueError):
    def __init__(self, link: str, reason: object) -> None:
        super().__init__(f"{link}: {reason}")


def _docstrings(root: ET.Element) -> Docstrings:
    return {
        (interface.get("name", ""), member.get("name", "")): " ".join("".join(docstring.itertext()).split())
        for interface in root.iter("interface")
        for member in (*interface.iter("method"), *interface.iter("property"))
        for docstring in member.iter()
        if docstring.tag.rpartition("}")[2] == DOCSTRING
    }


def _interface(interface: introspection.Interface, docstrings: Docstrings) -> Interface:
    def described(member: str) -> str:
        return docstrings.get((interface.name, member), "")

    return Interface(
        name=interface.name,
        methods=tuple(
            Method(
                name=method.name,
                arguments=tuple(Argument(name=each.name, signature=each.type.signature) for each in method.in_args),
                returns=tuple(each.type.signature for each in method.out_args),
                description=described(method.name),
            )
            for method in interface.methods
        ),
        properties=tuple(
            Property(
                name=each.name, signature=each.signature, access=each.access.value, description=described(each.name)
            )
            for each in interface.properties
        ),
    )


def interfaces_of(link: str, content: bytes) -> tuple[Interface, ...]:
    try:
        text = content.decode()
        root = ET.fromstring(text)
        node = introspection.Node.parse(text)
    except (UnicodeDecodeError, ET.ParseError, DBusFastError, ValueError) as error:
        raise UnreadableDescriptionError(link, error) from error
    docstrings = _docstrings(root)
    return tuple(_interface(each, docstrings) for each in node.interfaces)


def _installed(program: str | None) -> bool:
    if program is None:
        return True
    return Path(program).is_file() if Path(program).is_absolute() else shutil.which(program) is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusDescription:
    documents: Documents
    live: CommandSource

    async def _described(self, tool: Tool, destination: str, path: str) -> Attempt:
        interfaces: list[Interface] = []
        for link in tool.dbus_description:
            content = await self.documents.description(link)
            if isinstance(content, Unreadable):
                return failed(SOURCE, f"unreadable: {content.reason}")
            try:
                interfaces.extend(interfaces_of(link, content))
            except UnreadableDescriptionError as error:
                return failed(SOURCE, f"not a D-Bus description: {error}")
        return listed(SOURCE, dbus_commands(destination, (DbusObject(path=path, interfaces=tuple(interfaces)),)))

    def _launch(self, desktop: str) -> Command | str:
        found = self.documents.desktop_file(desktop)
        if found is None:
            return f"desktop entry {desktop} not found"
        entry = desktop_entry(found.content.decode(errors="replace"))
        if entry is None:
            return f"desktop entry {desktop} launches no application"
        if not _installed(entry.try_exec):
            return f"desktop entry {desktop} names a program that is not installed"
        return launch_command(entry, found.path)

    def _launch_of(self, tool: Tool) -> Command | str | None:
        if tool.launch:
            program = tool.launch[0]
            if not _installed(program):
                return f"the launch command names a program that is not installed: {program}"
            return program_launch_command(tool.alias, tool.launch)
        return None if tool.desktop is None else self._launch(tool.desktop)

    async def commands(self, tool: Tool, /) -> Attempt:
        if tool.dbus is None:
            return failed("dbus", "no D-Bus name declared")
        if tool.dbus_path is None or not tool.dbus_description:
            attempt = await self.live.commands(tool)
        else:
            attempt = await self._described(tool, tool.dbus, tool.dbus_path)
        launch = self._launch_of(tool) if attempt.commands else None
        if launch is None:
            return attempt
        if isinstance(launch, str):
            return replace(attempt, outcome=f"{attempt.outcome}, {launch}")
        return listed(attempt.source, (*attempt.commands, launch))
