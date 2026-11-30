from dataclasses import dataclass, field
from typing import Final

import pytest

from voice_bridge.features.control.abilities.serve_tools.domain.one_instance import Presence
from voice_bridge.features.control.abilities.serve_tools.implementation.one_instance import OneInstance, uri_of
from voice_bridge.features.control.domain.action import Action, DbusMethod, ProgramLaunch
from voice_bridge.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
from voice_bridge.features.control.domain.ports import Done, Failed, Outcome

pytestmark = pytest.mark.anyio

NAME: Final = "org.mpris.MediaPlayer2.vlc"
STRAY: Final = f"{NAME}.instance2047177"
FIP: Final = "https://radio.example/fip"
OPEN_URI: Final = DbusMethod(
    destination=NAME,
    path="/org/mpris/MediaPlayer2",
    interface="org.mpris.MediaPlayer2.Player",
    member="OpenUri",
    signature="s",
    returns="",
)
LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))
FREE: Final = Presence(owned=False, strays=())
RUNNING: Final = Presence(owned=True, strays=())


@dataclass(slots=True, kw_only=True)
class FakeNames:
    presence_of: Presence | Failed
    claim: Outcome = field(default_factory=lambda: Done(value=None))
    asked: list[str] = field(default_factory=list[str])

    async def presence(self, name: str, /) -> Presence | Failed:
        self.asked.append(f"presence {name}")
        return self.presence_of

    async def claimed(self, name: str, /) -> Outcome:
        self.asked.append(f"claimed {name}")
        return self.claim


@dataclass(slots=True, kw_only=True)
class FakeBus:
    answer: Outcome = field(default_factory=lambda: Done(value=None))
    calls: list[MethodCall] = field(default_factory=list[MethodCall])

    async def call(self, call: MethodCall, /) -> Outcome:
        self.calls.append(call)
        return self.answer

    async def read(self, read: PropertyRead, /) -> Outcome:
        return Failed(reason=f"not read: {read}")

    async def write(self, write: PropertyWrite, /) -> Outcome:
        return Failed(reason=f"not written: {write}")


@dataclass(slots=True, kw_only=True)
class FakeStart:
    outcome: Outcome = field(default_factory=lambda: Done(value=None))
    started: int = 0

    async def __call__(self) -> Outcome:
        self.started += 1
        return self.outcome


def instance(names: FakeNames, bus: FakeBus, *actions: Action) -> OneInstance:
    return OneInstance(alias="vlc", name=NAME, actions=actions or (LAUNCH, OPEN_URI), names=names, bus=bus)


async def launched(names: FakeNames, bus: FakeBus, start: FakeStart, *targets: str) -> Outcome:
    return await instance(names, bus).launch(targets, start)


def test_a_path_becomes_a_file_uri() -> None:
    assert uri_of("/home/me/a song.ogg") == "file:///home/me/a%20song.ogg"


def test_an_address_stays_as_given() -> None:
    assert uri_of(FIP) == FIP


async def test_a_tool_that_does_not_run_is_started() -> None:
    start = FakeStart()
    _ = await launched(FakeNames(presence_of=FREE), FakeBus(), start, FIP)
    assert start.started == 1


async def test_a_started_tool_is_done_once_it_takes_its_name() -> None:
    names = FakeNames(presence_of=FREE)
    assert await launched(names, FakeBus(), FakeStart(), FIP) == Done(value=None)
    assert names.asked == [f"presence {NAME}", f"claimed {NAME}"]


async def test_a_started_tool_that_never_takes_its_name_fails() -> None:
    names = FakeNames(presence_of=FREE, claim=Failed(reason="not taken"))
    assert await launched(names, FakeBus(), FakeStart(), FIP) == Failed(reason="not taken")


async def test_a_start_that_fails_is_not_waited_for() -> None:
    names = FakeNames(presence_of=FREE)
    assert await launched(names, FakeBus(), FakeStart(outcome=Failed(reason="cvlc is not installed")), FIP) == Failed(
        reason="cvlc is not installed"
    )
    assert names.asked == [f"presence {NAME}"]


async def test_a_bus_that_cannot_tell_starts_nothing() -> None:
    start = FakeStart()
    outcome = await launched(FakeNames(presence_of=Failed(reason="session bus unreachable")), FakeBus(), start, FIP)
    assert (outcome, start.started) == (Failed(reason="session bus unreachable"), 0)


async def test_a_running_tool_is_not_started_again() -> None:
    start = FakeStart()
    _ = await launched(FakeNames(presence_of=RUNNING), FakeBus(), start, FIP)
    assert start.started == 0


async def test_a_running_tool_opens_the_target_through_its_accepted_command() -> None:
    bus = FakeBus()
    _ = await launched(FakeNames(presence_of=RUNNING), bus, FakeStart(), "/home/me/song.ogg")
    assert bus.calls == [MethodCall(action=OPEN_URI, values=("file:///home/me/song.ogg",))]


async def test_an_opened_target_says_it_was_opened_in_the_running_tool() -> None:
    assert await launched(FakeNames(presence_of=RUNNING), FakeBus(), FakeStart(), FIP) == Done(
        value=f"vlc already runs under {NAME}: opened {FIP} in it, nothing started"
    )


async def test_an_opening_the_tool_refuses_gives_its_reason() -> None:
    bus = FakeBus(answer=Failed(reason="org.freedesktop.DBus.Error.Failed: bad URI"))
    assert await launched(FakeNames(presence_of=RUNNING), bus, FakeStart(), FIP) == Failed(
        reason="org.freedesktop.DBus.Error.Failed: bad URI"
    )


async def test_a_running_tool_without_an_opening_command_leaves_the_targets() -> None:
    outcome = await instance(FakeNames(presence_of=RUNNING), FakeBus(), LAUNCH).launch((FIP,), FakeStart())
    assert outcome == Failed(
        reason=f"vlc already runs under {NAME} and none of its accepted commands opens {FIP}: nothing started"
    )


async def test_a_running_tool_launched_without_targets_already_runs() -> None:
    assert await launched(FakeNames(presence_of=RUNNING), FakeBus(), FakeStart()) == Done(
        value=f"vlc already runs under {NAME}: nothing started"
    )


async def test_a_stray_instance_is_told_after_a_start() -> None:
    names = FakeNames(presence_of=Presence(owned=False, strays=(STRAY,)))
    assert await launched(names, FakeBus(), FakeStart(), FIP) == Done(
        value=f"done; also running under {STRAY}, which the bridge does not drive"
    )


async def test_a_stray_instance_is_told_after_an_opening() -> None:
    names = FakeNames(presence_of=Presence(owned=True, strays=(STRAY,)))
    opened = f"vlc already runs under {NAME}: opened {FIP} in it, nothing started"
    assert await launched(names, FakeBus(), FakeStart(), FIP) == Done(
        value=f"{opened}; also running under {STRAY}, which the bridge does not drive"
    )


async def test_a_stray_instance_is_told_after_a_failure() -> None:
    names = FakeNames(presence_of=Presence(owned=False, strays=(STRAY,)), claim=Failed(reason="not taken"))
    assert await launched(names, FakeBus(), FakeStart(), FIP) == Failed(
        reason=f"not taken; also running under {STRAY}, which the bridge does not drive"
    )
