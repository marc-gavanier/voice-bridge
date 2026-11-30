from voice_bridge.features.control.abilities.describe_tools.domain.desktop_entry import URIS
from voice_bridge.features.control.abilities.describe_tools.domain.program_launch import program_launch_command
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, Command
from voice_bridge.features.control.domain.action import ProgramLaunch


def test_a_declared_launch_command_starts_its_program_with_any_number_of_addresses() -> None:
    assert program_launch_command("VLC", ("cvlc", "--control", "dbus")) == Command(
        name="launch",
        title="Launch VLC",
        description="Starts cvlc --control dbus, followed by the paths or addresses given.",
        action=ProgramLaunch(argv=("cvlc", "--control", "dbus")),
        input_schema={
            "type": "object",
            "properties": {"targets": {"type": "array", "items": {"type": "string"}, "description": URIS}},
            "additionalProperties": False,
        },
        hints=NO_HINTS,
    )
