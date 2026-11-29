from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from voice_bridge.features.control.abilities.describe_tools.domain.sheet import Json

INTEGERS: Final = {
    "y": (0, 2**8 - 1),
    "n": (-(2**15), 2**15 - 1),
    "q": (0, 2**16 - 1),
    "i": (-(2**31), 2**31 - 1),
    "u": (0, 2**32 - 1),
    "x": (-(2**63), 2**63 - 1),
    "t": (0, 2**64 - 1),
}
SIMPLE: Final[dict[str, Json]] = {
    "b": {"type": "boolean"},
    "d": {"type": "number"},
    "s": {"type": "string"},
    "o": {"type": "string"},
    "g": {"type": "string"},
    "v": {},
}
UNSUPPORTED: Final = frozenset({"h"})


class MalformedSignatureError(ValueError):
    def __init__(self, signature: str) -> None:
        super().__init__(f"not a single complete D-Bus type: {signature!r}")


def _dictionary(signature: str, start: int) -> tuple[Json | None, int]:
    key, after_key = _parsed(signature, start)
    value, after_value = _parsed(signature, after_key)
    if signature[after_value : after_value + 1] != "}":
        raise MalformedSignatureError(signature)
    schema = None if key is None or value is None else {"type": "object", "additionalProperties": value}
    return schema, after_value + 1


def _array(signature: str, start: int) -> tuple[Json | None, int]:
    if signature[start : start + 1] == "{":
        return _dictionary(signature, start + 1)
    items, end = _parsed(signature, start)
    return (None if items is None else {"type": "array", "items": items}), end


def _structure(signature: str, start: int) -> tuple[Json | None, int]:
    members: list[Json | None] = []
    index = start
    while signature[index : index + 1] != ")":
        member, index = _parsed(signature, index)
        members.append(member)
    if not members or None in members:
        return None, index + 1
    count = len(members)
    return {"type": "array", "prefixItems": members, "minItems": count, "maxItems": count}, index + 1


def _parsed(signature: str, start: int) -> tuple[Json | None, int]:
    code = signature[start : start + 1]
    if code in INTEGERS:
        lowest, highest = INTEGERS[code]
        return {"type": "integer", "minimum": lowest, "maximum": highest}, start + 1
    if code in SIMPLE:
        return SIMPLE[code], start + 1
    if code in UNSUPPORTED:
        return None, start + 1
    if code == "a":
        return _array(signature, start + 1)
    if code == "(":
        return _structure(signature, start + 1)
    raise MalformedSignatureError(signature)


def schema_of(signature: str) -> Json | None:
    schema, end = _parsed(signature, 0)
    if end != len(signature):
        raise MalformedSignatureError(signature)
    return schema
