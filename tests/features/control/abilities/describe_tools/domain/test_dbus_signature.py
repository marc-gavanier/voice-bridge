import re

import pytest

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_signature import (
    MalformedSignatureError,
    schema_of,
)
from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Json


def integer(lowest: int, highest: int) -> Json:
    return {"type": "integer", "minimum": lowest, "maximum": highest}


@pytest.mark.parametrize(
    ("signature", "schema"),
    [
        ("y", integer(0, 255)),
        ("n", integer(-32768, 32767)),
        ("q", integer(0, 65535)),
        ("i", integer(-2147483648, 2147483647)),
        ("u", integer(0, 4294967295)),
        ("x", integer(-9223372036854775808, 9223372036854775807)),
        ("t", integer(0, 18446744073709551615)),
        ("b", {"type": "boolean"}),
        ("d", {"type": "number"}),
        ("s", {"type": "string"}),
        ("o", {"type": "string"}),
        ("g", {"type": "string"}),
        ("v", {}),
    ],
)
def test_a_basic_type_has_its_json_schema(signature: str, schema: Json) -> None:
    assert schema_of(signature) == schema


def test_an_array_holds_items_of_its_type() -> None:
    assert schema_of("as") == {"type": "array", "items": {"type": "string"}}


def test_a_dictionary_is_an_object_of_its_values() -> None:
    assert schema_of("a{sv}") == {"type": "object", "additionalProperties": {}}


def test_a_structure_is_an_array_of_its_members_in_order() -> None:
    assert schema_of("(sb)") == {
        "type": "array",
        "prefixItems": [{"type": "string"}, {"type": "boolean"}],
        "minItems": 2,
        "maxItems": 2,
    }


def test_types_nest() -> None:
    assert schema_of("a{s(ad)}") == {
        "type": "object",
        "additionalProperties": {
            "type": "array",
            "prefixItems": [{"type": "array", "items": {"type": "number"}}],
            "minItems": 1,
            "maxItems": 1,
        },
    }


@pytest.mark.parametrize("signature", ["h", "ah", "a{sh}", "a{hs}", "(sh)", "()"])
def test_a_file_descriptor_anywhere_cannot_be_given_in_json(signature: str) -> None:
    assert schema_of(signature) is None


@pytest.mark.parametrize("signature", ["", "z", "ss", "a", "a{s", "a{sv", "a{svs}", "(s", "(sz)"])
def test_a_malformed_or_multiple_signature_is_refused(signature: str) -> None:
    with pytest.raises(MalformedSignatureError, match=re.escape(repr(signature))):
        _ = schema_of(signature)
