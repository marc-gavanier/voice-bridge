from dataclasses import dataclass, replace
from functools import reduce
from typing import Final

from voice_bridge.features.control.domain.action import Action, DbusMethod, DbusProperty
from voice_bridge.features.control.domain.running import Running


@dataclass(frozen=True, slots=True, kw_only=True)
class Activity:
    interface: str
    property: str
    active: str


ACTIVITIES: Final = (Activity(interface="org.mpris.MediaPlayer2.Player", property="PlaybackStatus", active="Playing"),)


@dataclass(frozen=True, slots=True, kw_only=True)
class Watched:
    alias: str
    destination: str
    path: str
    activity: Activity | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    tool: Watched
    name: str
    owner: str
    status: str | None
    rank: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Watch:
    seen: tuple[Seen, ...]
    ranks: int


NOTHING_SEEN: Final = Watch(seen=(), ranks=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadStatus:
    name: str
    path: str
    activity: Activity
    fresh: bool


def watched_of(alias: str, actions: tuple[Action, ...]) -> Watched | None:
    calls = tuple(action for action in actions if isinstance(action, DbusMethod | DbusProperty))
    if not calls:
        return None
    standard = next(
        ((activity, call) for call in calls for activity in ACTIVITIES if activity.interface == call.interface), None
    )
    if standard is None:
        return Watched(alias=alias, destination=calls[0].destination, path=calls[0].path, activity=None)
    activity, call = standard
    return Watched(alias=alias, destination=call.destination, path=call.path, activity=activity)


def _tool_named(tools: tuple[Watched, ...], name: str) -> Watched | None:
    return next((tool for tool in tools if name == tool.destination or name.startswith(f"{tool.destination}.")), None)


def watched_name(tools: tuple[Watched, ...], name: str) -> bool:
    return _tool_named(tools, name) is not None


def owner_changed(
    watch: Watch, tools: tuple[Watched, ...], name: str, owner: str, *, fresh: bool
) -> tuple[Watch, tuple[ReadStatus, ...]]:
    tool = _tool_named(tools, name)
    if tool is None:
        return watch, ()
    others = tuple(seen for seen in watch.seen if seen.name != name)
    if not owner:
        return replace(watch, seen=others), ()
    seen = Seen(tool=tool, name=name, owner=owner, status=None, rank=None)
    if tool.activity is None:
        return replace(watch, seen=(*others, seen)), ()
    read = ReadStatus(name=name, path=tool.path, activity=tool.activity, fresh=fresh)
    return replace(watch, seen=(*others, seen)), (read,)


def _active(seen: Seen) -> bool:
    return seen.tool.activity is not None and seen.status == seen.tool.activity.active


def _status(watch: Watch, seen: Seen, status: str, *, ranked: bool) -> Watch:
    changed = replace(seen, status=status)
    rises = ranked and not _active(seen) and _active(changed)
    ranks = watch.ranks + 1 if rises else watch.ranks
    now = replace(changed, rank=ranks) if rises else changed
    return Watch(seen=tuple(now if each is seen else each for each in watch.seen), ranks=ranks)


def status_read(watch: Watch, name: str, status: str, *, fresh: bool) -> Watch:
    seen = next((each for each in watch.seen if each.name == name and each.status is None), None)
    return watch if seen is None else _status(watch, seen, status, ranked=fresh)


def _signalled(seen: Seen, owner: str, path: str, interface: str) -> bool:
    activity = seen.tool.activity
    return activity is not None and (seen.owner, seen.tool.path, activity.interface) == (owner, path, interface)


def status_changed(watch: Watch, owner: str, path: str, interface: str, status: str) -> Watch:
    signalled = tuple(each for each in watch.seen if _signalled(each, owner, path, interface))
    return reduce(lambda changed, seen: _status(changed, seen, status, ranked=True), signalled, watch)


def running(watch: Watch) -> tuple[Running, ...]:
    return tuple(
        Running(alias=seen.tool.alias, name=seen.name, active=_active(seen), rank=seen.rank) for seen in watch.seen
    )
