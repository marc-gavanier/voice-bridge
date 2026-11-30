from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    NotAnOrder,
    Order,
    ToolCommands,
    recognized,
    words_of,
)
from voice_bridge.features.control.domain.action import DbusMethod

WORDS = st.from_regex(r"[A-Za-z][a-z]{0,8}( [A-Za-z][a-z]{0,8}){0,2}", fullmatch=True)
MEMBERS = st.from_regex(r"[A-Z][a-z]{1,8}([A-Z][a-z]{1,8}){0,2}", fullmatch=True)
PUNCTUATION = st.sampled_from(["", ".", ",", "!", "?", " ..."])


def tool(alias: str, member: str) -> ToolCommands:
    action = DbusMethod(
        destination="org.example.app", path="/", interface="org.example", member=member, signature="", returns=""
    )
    return ToolCommands(alias=alias, commands=(Command(name=f"org.example.{member}", title=member, action=action),))


def said(alias: str, member: str, mark: str) -> str:
    return f"{alias}{mark} {member}{mark}"


def command_of(text: str, tools: tuple[ToolCommands, ...]) -> str | None:
    recognition = recognized(text, None, tools)
    return recognition.command if isinstance(recognition, Order) else None


@given(st.text())
def test_words_are_found_again_in_words(text: str) -> None:
    assert words_of(words_of(text)) == words_of(text)


@given(WORDS, MEMBERS, PUNCTUATION)
def test_an_alias_then_a_title_however_punctuated_is_an_order(alias: str, member: str, mark: str) -> None:
    assert command_of(said(alias, member, mark), (tool(alias, member),)) == f"org.example.{member}"


@given(WORDS, MEMBERS)
def test_a_title_alone_is_never_an_order(alias: str, member: str) -> None:
    assert recognized(member, None, (tool(alias, member),)) == NotAnOrder()
