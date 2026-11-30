import io
from dataclasses import replace

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import Question, signature
from voice_bridge.features.control.abilities.authorize_tools.implementation.terminal_consent import TerminalConsent
from voice_bridge.features.control.domain.tool import McpServer, Tool

CHRONO = Tool(
    alias="chrono",
    command="chrono",
    mcp=McpServer(command="chrono", args=("mcp",)),
    dbus="org.example.Chrono",
    dbus_path=None,
    dbus_description=(),
    desktop=None,
    launch=(),
)
FIRST = Question(tool=CHRONO, commands=())
ON_THE_BUS = Question(
    tool=Tool(
        alias="vlc",
        dbus="org.mpris.MediaPlayer2.vlc",
        command=None,
        mcp=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    ),
    commands=(),
)
AGAIN = Question(
    tool=Tool(
        alias="chrono",
        command="chrono",
        mcp=None,
        dbus=None,
        dbus_path=None,
        dbus_description=(),
        desktop=None,
        launch=(),
    ),
    commands=(signature("lap", {}), signature("stop", {})),
)


def answered(text: str) -> tuple[TerminalConsent, io.StringIO]:
    shown = io.StringIO()
    return TerminalConsent(incoming=io.StringIO(text), outgoing=shown), shown


def test_yes_accepts_the_tool() -> None:
    consent, _ = answered("yes\n")
    assert consent.ask(FIRST) == "accepted"


def test_y_in_any_case_accepts_the_tool() -> None:
    consent, _ = answered(" Y \n")
    assert consent.ask(FIRST) == "accepted"


def test_no_refuses_the_tool() -> None:
    consent, _ = answered("no\n")
    assert consent.ask(FIRST) == "refused"


def test_n_refuses_the_tool() -> None:
    consent, _ = answered("n\n")
    assert consent.ask(FIRST) == "refused"


def test_any_other_answer_asks_again_until_the_user_chooses() -> None:
    consent, _ = answered("\nmaybe\nn\n")
    assert consent.ask(FIRST) == "refused"


def test_an_answer_not_understood_says_what_to_answer() -> None:
    consent, shown = answered("maybe\n")
    _ = consent.ask(FIRST)
    assert shown.getvalue().endswith("[y/n] Answer yes or no: ")


def test_the_end_of_the_input_leaves_the_tool_unanswered() -> None:
    consent, _ = answered("maybe\n")
    assert consent.ask(FIRST) is None


def test_a_first_question_says_how_the_tool_is_declared_and_what_accepting_does() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(FIRST)
    assert shown.getvalue() == (
        "chrono is declared with the command chrono, the MCP server chrono mcp, the D-Bus name org.example.Chrono.\n"
        "Accepting it lets the assistant and the bridge run it, and draws up its command sheet by running it.\n"
        "Accept chrono? [y/n] "
    )


def test_a_tool_reached_only_on_the_bus_is_described_without_being_run() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(ON_THE_BUS)
    assert shown.getvalue() == (
        "vlc is declared with the D-Bus name org.mpris.MediaPlayer2.vlc.\n"
        "Accepting it lets the assistant and the bridge use it, and draws up its command sheet from its D-Bus "
        "introspection, without starting it.\n"
        "Accept vlc? [y/n] "
    )


DESCRIBED = Question(
    tool=Tool(
        alias="vlc",
        dbus="org.mpris.MediaPlayer2.vlc",
        dbus_path="/org/mpris/MediaPlayer2",
        dbus_description=("https://example.org/org.mpris.MediaPlayer2.xml", "/home/me/player.xml"),
        desktop="vlc",
        command=None,
        mcp=None,
        launch=(),
    ),
    commands=(),
)


def test_a_described_tool_names_its_descriptions_and_its_desktop_entry() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(DESCRIBED)
    assert shown.getvalue() == (
        "vlc is declared with the D-Bus name org.mpris.MediaPlayer2.vlc, described by "
        "https://example.org/org.mpris.MediaPlayer2.xml and /home/me/player.xml, launched from the desktop "
        "entry vlc.\n"
        "Accepting it lets the assistant and the bridge use it, and draws up its command sheet from these "
        "descriptions and this entry, without starting it nor asking it anything.\n"
        "Accept vlc? [y/n] "
    )


def test_a_new_version_lists_its_new_or_changed_commands() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(AGAIN)
    assert shown.getvalue() == (
        "A new version of chrono brings new or changed commands: lap, stop.\n"
        "Refusing them refuses chrono, which then can no longer be run.\n"
        "Accept chrono with these commands? [y/n] "
    )


def test_a_tool_described_without_a_desktop_entry_names_only_its_descriptions() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(Question(tool=replace(DESCRIBED.tool, desktop=None), commands=()))
    assert shown.getvalue().splitlines()[1] == (
        "Accepting it lets the assistant and the bridge use it, and draws up its command sheet from these "
        "descriptions, without starting it nor asking it anything."
    )


def test_a_tool_with_a_launch_command_shows_the_command_it_is_launched_with() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(
        Question(tool=replace(DESCRIBED.tool, desktop=None, launch=("cvlc", "--control", "dbus")), commands=())
    )
    assert shown.getvalue().splitlines()[0] == (
        "vlc is declared with the D-Bus name org.mpris.MediaPlayer2.vlc, described by "
        "https://example.org/org.mpris.MediaPlayer2.xml and /home/me/player.xml, launched by the command "
        "cvlc --control dbus followed by the paths or addresses it is given."
    )
