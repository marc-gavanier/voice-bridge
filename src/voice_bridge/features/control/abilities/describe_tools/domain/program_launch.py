from voice_bridge.features.control.abilities.describe_tools.domain.desktop_entry import targets_input
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import NO_HINTS, Command
from voice_bridge.features.control.domain.action import ProgramLaunch


def program_launch_command(alias: str, argv: tuple[str, ...]) -> Command:
    return Command(
        name="launch",
        title=f"Launch {alias}",
        description=f"Starts {' '.join(argv)}, followed by the paths or addresses given.",
        input_schema=targets_input("uris"),
        action=ProgramLaunch(argv=argv),
        hints=NO_HINTS,
    )
