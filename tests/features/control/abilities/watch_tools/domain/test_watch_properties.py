from functools import reduce
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.watch_tools.domain.watch import (
    ACTIVITIES,
    NOTHING_SEEN,
    Watch,
    Watched,
    owner_changed,
    running,
    status_changed,
    status_read,
)

PATH: Final = "/org/mpris/MediaPlayer2"
(ACTIVITY,) = ACTIVITIES
TOOLS: Final = (
    Watched(alias="One", destination="org.mpris.MediaPlayer2.one", path=PATH, activity=ACTIVITY),
    Watched(alias="Two", destination="org.mpris.MediaPlayer2.two", path=PATH, activity=ACTIVITY),
)
NAMES = st.sampled_from(["org.mpris.MediaPlayer2.one", "org.mpris.MediaPlayer2.two.instance7", "org.else"])
OWNERS = st.sampled_from(["", ":1.1", ":1.2"])
STATUSES = st.sampled_from(["Playing", "Paused", "Stopped"])

type Change = tuple[str, str, str, bool]

CHANGES = st.tuples(st.sampled_from(["owner", "read", "signal"]), NAMES | OWNERS, OWNERS | STATUSES, st.booleans())


def changed(watch: Watch, change: Change) -> Watch:
    kind, first, second, fresh = change
    if kind == "owner":
        return owner_changed(watch, TOOLS, first, second, fresh=fresh)[0]
    if kind == "read":
        return status_read(watch, first, second, fresh=fresh)
    return status_changed(watch, first, PATH, ACTIVITY.interface, second)


def after(changes: list[Change]) -> Watch:
    return reduce(changed, changes, NOTHING_SEEN)


def ranks(watch: Watch) -> list[int]:
    return [each.rank for each in running(watch) if each.rank is not None]


@given(st.lists(CHANGES))
def test_no_two_running_tools_share_a_rank(changes: list[Change]) -> None:
    assert len(set(ranks(after(changes)))) == len(ranks(after(changes)))


@given(st.lists(CHANGES), NAMES)
def test_a_name_that_leaves_no_longer_runs(changes: list[Change], name: str) -> None:
    left = owner_changed(after(changes), TOOLS, name, "", fresh=True)[0]
    assert name not in {each.name for each in running(left)}


@given(st.lists(CHANGES))
def test_a_name_runs_once_at_most(changes: list[Change]) -> None:
    names = [each.name for each in running(after(changes))]
    assert len(set(names)) == len(names)
