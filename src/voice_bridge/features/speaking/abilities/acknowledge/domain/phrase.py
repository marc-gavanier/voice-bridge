import re
from dataclasses import dataclass
from typing import Final

AROUND: Final = (
    " \t\"'"
    "\N{LEFT-POINTING DOUBLE ANGLE QUOTATION MARK}\N{RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK}"
    "\N{LEFT DOUBLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}"
    "\N{NO-BREAK SPACE}\N{NARROW NO-BREAK SPACE}"
)
MARKUP: Final = re.compile(r"[*_`#<>\[\]{}|\n\r]")
INNER_END: Final = re.compile(r"[.!?\N{HORIZONTAL ELLIPSIS}](?=.*\w)")


@dataclass(frozen=True, slots=True, kw_only=True)
class PhraseRules:
    most_words: int
    forbidden: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PhraseRefused:
    reason: str
    phrase: str
    matched: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PhraseOutcome:
    words: str
    sentence: str | None
    source: str
    reason: str | None
    phrasing: float | None
    voicing: float | None
    waited: float


def _forbidden(phrase: str, rules: PhraseRules) -> str | None:
    found = (re.search(pattern, phrase, re.IGNORECASE) for pattern in rules.forbidden)
    return next((match.group(0) for match in found if match is not None), None)


def _reason(phrase: str, rules: PhraseRules, last: str | None, matched: str | None) -> str | None:
    words = phrase.split()
    failures = (
        (not words, "empty"),
        (MARKUP.search(phrase) is not None, "markup"),
        (INNER_END.search(phrase) is not None, "several sentences"),
        (len(words) > rules.most_words, "too long"),
        (matched is not None, "forbidden"),
        (last is not None and phrase.casefold() == last.casefold(), "repeated"),
    )
    return next((reason for failed, reason in failures if failed), None)


def checked(text: str, rules: PhraseRules, *, last: str | None) -> str | PhraseRefused:
    phrase = text.strip(AROUND)
    matched = _forbidden(phrase, rules)
    reason = _reason(phrase, rules, last, matched)
    if reason is None:
        return phrase
    return PhraseRefused(reason=reason, phrase=phrase, matched=matched)
