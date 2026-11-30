from typing import Final

from voice_bridge.features.control.abilities.watch_tools.domain.watch import (
    ACTIVITIES,
    NOTHING_SEEN,
    ReadStatus,
    Watch,
    Watched,
    owner_changed,
    running,
    status_changed,
    status_read,
    watched_name,
    watched_of,
)
from voice_bridge.features.control.domain.action import DbusMethod, DbusProperty, DesktopLaunch
from voice_bridge.features.control.domain.running import Running

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
ROOT: Final = "org.mpris.MediaPlayer2"
DESTINATION: Final = "org.mpris.MediaPlayer2.player"
PATH: Final = "/org/mpris/MediaPlayer2"
(ACTIVITY,) = ACTIVITIES
WATCHED: Final = Watched(alias="Player", destination=DESTINATION, path=PATH, activity=ACTIVITY)
OTHER: Final = Watched(alias="Other", destination="org.mpris.MediaPlayer2.other", path=PATH, activity=ACTIVITY)
QUIET: Final = Watched(alias="Quiet", destination="org.example.quiet", path="/", activity=None)
TOOLS: Final = (WATCHED, OTHER, QUIET)


def method(interface: str, member: str, path: str) -> DbusMethod:
    return DbusMethod(destination=DESTINATION, path=path, interface=interface, member=member, signature="", returns="")


def appeared(watch: Watch, name: str, owner: str, *, fresh: bool) -> Watch:
    seen, _ = owner_changed(watch, TOOLS, name, owner, fresh=fresh)
    return seen


def started(name: str, owner: str) -> Watch:
    return appeared(NOTHING_SEEN, name, owner, fresh=False)


def playing_since_start() -> Watch:
    return status_read(started(DESTINATION, ":1.1"), DESTINATION, "Playing", fresh=False)


def the_other_paused_since_start() -> Watch:
    both = appeared(playing_since_start(), OTHER.destination, ":1.2", fresh=False)
    return status_read(both, OTHER.destination, "Paused", fresh=False)


def the_other_starts_playing() -> Watch:
    return status_changed(the_other_paused_since_start(), ":1.2", PATH, PLAYER, "Playing")


def test_a_tool_is_watched_from_its_accepted_actions() -> None:
    actions = (method(ROOT, "Quit", PATH), method(PLAYER, "Pause", PATH))
    assert watched_of("Player", actions) == WATCHED


def test_a_tool_without_the_interface_of_an_activity_is_watched_for_its_presence() -> None:
    assert watched_of("App", (method("org.example", "Do", "/app"),)) == Watched(
        alias="App", destination=DESTINATION, path="/app", activity=None
    )


def test_a_property_tells_the_interface_of_an_activity_too() -> None:
    volume = DbusProperty(
        destination=DESTINATION, path=PATH, interface=PLAYER, property="Volume", signature="d", operation="set"
    )
    assert watched_of("Player", (volume,)) == WATCHED


def test_a_tool_without_a_d_bus_action_is_not_watched() -> None:
    assert watched_of("App", (DesktopLaunch(entry="app.desktop", targets=None),)) is None


def test_a_tool_that_appears_is_running_and_not_active() -> None:
    seen = Running(alias="Player", name=DESTINATION, active=False, rank=None)
    assert running(started(DESTINATION, ":1.1")) == (seen,)


def test_a_tool_that_appears_has_its_status_read() -> None:
    _, reads = owner_changed(NOTHING_SEEN, TOOLS, DESTINATION, ":1.1", fresh=True)
    assert reads == (ReadStatus(name=DESTINATION, path=PATH, activity=ACTIVITY, fresh=True),)


def test_a_tool_without_an_activity_has_nothing_read() -> None:
    _, reads = owner_changed(NOTHING_SEEN, TOOLS, QUIET.destination, ":1.1", fresh=True)
    assert reads == ()


def test_an_instance_of_a_tool_under_its_name_is_the_tool() -> None:
    instance = f"{DESTINATION}.instance4242"
    assert running(started(instance, ":1.1")) == (Running(alias="Player", name=instance, active=False, rank=None),)


def test_a_name_that_only_begins_like_a_tool_is_not_the_tool() -> None:
    assert running(started(f"{DESTINATION}s", ":1.1")) == ()


def test_a_name_of_no_tool_is_not_watched() -> None:
    assert owner_changed(NOTHING_SEEN, TOOLS, "org.example.else", ":1.1", fresh=True) == (NOTHING_SEEN, ())


def test_a_tool_that_leaves_the_bus_no_longer_runs() -> None:
    assert running(appeared(started(DESTINATION, ":1.1"), DESTINATION, "", fresh=True)) == ()


def test_a_tool_that_changes_owner_runs_once() -> None:
    changed = appeared(playing_since_start(), DESTINATION, ":1.9", fresh=True)
    assert running(changed) == (Running(alias="Player", name=DESTINATION, active=False, rank=None),)


def test_a_tool_found_playing_at_the_start_has_no_rank() -> None:
    assert running(playing_since_start()) == (Running(alias="Player", name=DESTINATION, active=True, rank=None),)


def test_a_tool_found_playing_after_it_appeared_is_ranked() -> None:
    fresh = status_read(appeared(NOTHING_SEEN, DESTINATION, ":1.1", fresh=True), DESTINATION, "Playing", fresh=True)
    assert running(fresh) == (Running(alias="Player", name=DESTINATION, active=True, rank=1),)


def test_a_status_read_after_a_signal_is_ignored() -> None:
    signalled = status_changed(started(DESTINATION, ":1.1"), ":1.1", PATH, PLAYER, "Playing")
    late = status_read(signalled, DESTINATION, "Paused", fresh=False)
    assert running(late) == (Running(alias="Player", name=DESTINATION, active=True, rank=1),)


def test_a_tool_that_starts_playing_is_ranked_after_the_others() -> None:
    assert running(the_other_starts_playing()) == (
        Running(alias="Player", name=DESTINATION, active=True, rank=None),
        Running(alias="Other", name=OTHER.destination, active=True, rank=1),
    )


def test_a_tool_that_goes_on_playing_keeps_its_rank() -> None:
    again = status_changed(the_other_starts_playing(), ":1.2", PATH, PLAYER, "Playing")
    assert running(again) == running(the_other_starts_playing())


def test_a_tool_that_pauses_is_no_longer_active() -> None:
    paused = status_changed(playing_since_start(), ":1.1", PATH, PLAYER, "Paused")
    assert running(paused) == (Running(alias="Player", name=DESTINATION, active=False, rank=None),)


def test_a_change_on_another_interface_is_ignored() -> None:
    assert status_changed(playing_since_start(), ":1.1", PATH, ROOT, "Paused") == playing_since_start()


def test_a_change_on_another_path_is_ignored() -> None:
    assert status_changed(playing_since_start(), ":1.1", "/else", PLAYER, "Paused") == playing_since_start()


def test_a_change_of_another_owner_is_ignored() -> None:
    assert status_changed(playing_since_start(), ":1.7", PATH, PLAYER, "Paused") == playing_since_start()


def test_a_change_of_a_tool_without_an_activity_is_ignored() -> None:
    quiet = started(QUIET.destination, ":1.3")
    assert status_changed(quiet, ":1.3", "/", PLAYER, "Playing") == quiet


def test_every_name_of_one_owner_changes_with_its_signal() -> None:
    instance = f"{DESTINATION}.instance4242"
    both = appeared(started(DESTINATION, ":1.1"), instance, ":1.1", fresh=False)
    assert running(status_changed(both, ":1.1", PATH, PLAYER, "Playing")) == (
        Running(alias="Player", name=DESTINATION, active=True, rank=1),
        Running(alias="Player", name=instance, active=True, rank=2),
    )


def test_the_name_of_a_tool_is_watched() -> None:
    assert watched_name(TOOLS, f"{DESTINATION}.instance4242")


def test_another_name_is_not_watched() -> None:
    assert not watched_name(TOOLS, "org.example.else")
