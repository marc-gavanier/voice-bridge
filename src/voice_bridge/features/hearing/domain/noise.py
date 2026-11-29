import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Hallucinations:
    texts: frozenset[str]
    prefixes: tuple[str, ...]


def normalized(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s'-]", " ", text).split()).strip("- ").lower()


def is_noise(text: str, hallucinations: Hallucinations) -> bool:
    heard = normalized(text)
    return heard in hallucinations.texts or heard.startswith(hallucinations.prefixes)
