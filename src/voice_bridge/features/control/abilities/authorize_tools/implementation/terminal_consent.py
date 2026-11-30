import shlex
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from typing import TextIO

    from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import Decision, Question
    from voice_bridge.features.control.domain.tool import Tool

ANSWERS: Final[dict[str, Decision]] = {"y": "accepted", "yes": "accepted", "n": "refused", "no": "refused"}


def _ways(tool: Tool) -> str:
    ways = [
        *([f"the command {tool.command}"] if tool.command is not None else []),
        *([f"the MCP server {shlex.join((tool.mcp.command, *tool.mcp.args))}"] if tool.mcp is not None else []),
        *([f"the D-Bus name {tool.dbus}"] if tool.dbus is not None else []),
        *([f"described by {' and '.join(tool.dbus_description)}"] if tool.dbus_description else []),
        *([f"launched from the desktop entry {tool.desktop}"] if tool.desktop is not None else []),
        *(
            [f"launched by the command {shlex.join(tool.launch)} followed by the paths or addresses it is given"]
            if tool.launch
            else []
        ),
    ]
    return ", ".join(ways)


def _accepting(tool: Tool) -> str:
    if tool.command is None and tool.mcp is None and tool.dbus_description:
        sources = "these descriptions" if tool.desktop is None else "these descriptions and this entry"
        return (
            f"Accepting it lets the assistant and the bridge use it, and draws up its command sheet from {sources}, "
            "without starting it nor asking it anything."
        )
    if tool.command is None and tool.mcp is None:
        return (
            "Accepting it lets the assistant and the bridge use it, and draws up its command sheet from its D-Bus "
            "introspection, without starting it."
        )
    return "Accepting it lets the assistant and the bridge run it, and draws up its command sheet by running it."


def _question(question: Question) -> str:
    alias = question.tool.alias
    if not question.commands:
        return f"{alias} is declared with {_ways(question.tool)}.\n{_accepting(question.tool)}\nAccept {alias}? [y/n] "
    names = ", ".join(each.name for each in question.commands)
    return (
        f"A new version of {alias} brings new or changed commands: {names}.\n"
        f"Refusing them refuses {alias}, which then can no longer be run.\n"
        f"Accept {alias} with these commands? [y/n] "
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TerminalConsent:
    incoming: TextIO
    outgoing: TextIO

    def ask(self, question: Question, /) -> Decision | None:
        _ = self.outgoing.write(_question(question))
        _ = self.outgoing.flush()
        for line in self.incoming:
            answer = ANSWERS.get(line.strip().casefold())
            if answer is not None:
                return answer
            _ = self.outgoing.write("Answer yes or no: ")
            _ = self.outgoing.flush()
        return None
