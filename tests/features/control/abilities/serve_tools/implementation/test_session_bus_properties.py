import pytest
from dbus_fast import SignatureTree
from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.serve_tools.implementation.session_bus import (
    INTEGERS,
    NotCarriedError,
    dbus_value,
    json_value,
)


def converted(signature: str, value: object) -> object:
    return dbus_value(SignatureTree(signature).types[0], value)


CODES = st.sampled_from(sorted(INTEGERS))
TEXTS = st.text(alphabet=st.characters(exclude_characters="\0"))


@given(CODES, st.data())
def test_every_integer_within_its_type_is_carried(code: str, data: st.DataObject) -> None:
    lowest, highest = INTEGERS[code]
    value = data.draw(st.integers(min_value=lowest, max_value=highest))
    assert converted(code, value) == value


@given(CODES, st.integers(min_value=1))
def test_every_integer_beyond_its_type_is_refused(code: str, beyond: int) -> None:
    with pytest.raises(NotCarriedError):
        _ = converted(code, INTEGERS[code][1] + beyond)


@given(st.lists(TEXTS))
def test_every_list_of_texts_is_carried_as_it_is(texts: list[str]) -> None:
    assert converted("as", texts) == texts


@given(st.dictionaries(TEXTS, st.one_of(st.booleans(), st.integers(-(2**63), 2**63 - 1), TEXTS)))
def test_every_dictionary_of_variants_comes_back_as_it_went(entries: dict[str, object]) -> None:
    assert json_value(converted("a{sv}", entries)) == entries


@given(TEXTS, TEXTS)
def test_no_text_holding_a_nul_is_carried(before: str, after: str) -> None:
    with pytest.raises(NotCarriedError):
        _ = converted("s", f"{before}\0{after}")
