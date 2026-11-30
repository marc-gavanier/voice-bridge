from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.serve_tools.domain.calls import Launch, Start, call_of, target_refusal
from voice_bridge.features.control.domain.action import DesktopLaunch, ProgramLaunch

WITHOUT_NUL = st.text().filter(lambda text: "\0" not in text)
SCHEMES = st.from_regex(r"[A-Za-z][A-Za-z0-9+.-]{0,8}", fullmatch=True)


def absolute(rest: str) -> str:
    return f"/{rest}"


def option(rest: str) -> str:
    return f"-{rest}"


TARGETS = st.one_of(st.text(), WITHOUT_NUL.map(absolute), st.text().map(option))
LAUNCH = DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")
PROGRAM = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def uri(scheme: str, rest: str) -> str:
    return f"{scheme}:{rest}"


def options_passed(targets: list[str]) -> list[str]:
    call = call_of(LAUNCH, {}, {"targets": targets})
    passed = call.targets if isinstance(call, Launch) else ()
    return [each for each in passed if each.startswith("-")]


def options_started(targets: list[str]) -> list[str]:
    call = call_of(PROGRAM, {}, {"targets": targets})
    passed = call.targets if isinstance(call, Start) else ()
    return [each for each in passed if each.startswith("-")]


@given(WITHOUT_NUL)
def test_every_absolute_path_is_a_target(rest: str) -> None:
    assert target_refusal(f"/{rest}") is None


@given(SCHEMES, WITHOUT_NUL.filter(bool))
def test_every_absolute_uri_is_a_target(scheme: str, rest: str) -> None:
    assert target_refusal(uri(scheme, rest)) is None


@given(st.text())
def test_nothing_that_looks_like_an_option_is_a_target(rest: str) -> None:
    assert target_refusal(f"-{rest}") is not None


@given(st.lists(TARGETS))
def test_a_launch_never_passes_an_option(targets: list[str]) -> None:
    assert options_passed(targets) == []


@given(st.lists(TARGETS))
def test_a_declared_launch_never_passes_an_option(targets: list[str]) -> None:
    assert options_started(targets) == []
