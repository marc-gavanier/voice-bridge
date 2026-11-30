from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, assert_never

if TYPE_CHECKING:
    from collections.abc import Mapping

LONGEST_SENTENCE: Final = 300


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    sentence: str
    kind: str
    expires_after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class UnknownKind:
    kind: str
    known: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NothingToSay:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class TooLong:
    length: int
    longest: int


type Refusal = UnknownKind | NothingToSay | TooLong


def notification_of(sentence: str, kind: str, expiries: Mapping[str, float]) -> Notification | Refusal:
    said = " ".join(sentence.split())
    if kind not in expiries:
        return UnknownKind(kind=kind, known=tuple(sorted(expiries)))
    if not said:
        return NothingToSay()
    if len(said) > LONGEST_SENTENCE:
        return TooLong(length=len(said), longest=LONGEST_SENTENCE)
    return Notification(sentence=said, kind=kind, expires_after=expiries[kind])


def reason(refusal: Refusal) -> str:
    match refusal:
        case UnknownKind(kind=kind, known=known):
            return f"unknown kind {kind!r}: the kinds are {', '.join(known)}"
        case NothingToSay():
            return "the sentence says nothing"
        case TooLong(length=length, longest=longest):
            return f"the sentence holds {length} characters, at most {longest}"
        case _:
            assert_never(refusal)
