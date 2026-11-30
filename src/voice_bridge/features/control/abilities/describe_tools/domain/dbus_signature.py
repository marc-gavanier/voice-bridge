from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True, kw_only=True)
class MalformedSignature:
    signature: str


type _Parsed = tuple[Json, int] | None


def _dictionary(signature: str, start: int) -> _Parsed:
    key = _parsed(signature, start)
    if key is None:
        return None
    value = _parsed(signature, key[1])
    if value is None or signature[value[1] : value[1] + 1] != "}":
        return None
    schema = None if key[0] is None or value[0] is None else {"type": "object", "additionalProperties": value[0]}
    return schema, value[1] + 1


def _array(signature: str, start: int) -> _Parsed:
    if signature[start : start + 1] == "{":
        return _dictionary(signature, start + 1)
    items = _parsed(signature, start)
    if items is None:
        return None
    return (None if items[0] is None else {"type": "array", "items": items[0]}), items[1]


def _structure(signature: str, start: int) -> _Parsed:
    members: list[Json] = []
    index = start
    while signature[index : index + 1] != ")":
        member = _parsed(signature, index)
        if member is None:
            return None
        members.append(member[0])
        index = member[1]
    if not members or None in members:
        return None, index + 1
    count = len(members)
    return {"type": "array", "prefixItems": members, "minItems": count, "maxItems": count}, index + 1


def _parsed(signature: str, start: int) -> _Parsed:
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
    return None


def schema_of(signature: str) -> Json | MalformedSignature:
    parsed = _parsed(signature, 0)
    if parsed is None or parsed[1] != len(signature):
        return MalformedSignature(signature=signature)
    return parsed[0]
