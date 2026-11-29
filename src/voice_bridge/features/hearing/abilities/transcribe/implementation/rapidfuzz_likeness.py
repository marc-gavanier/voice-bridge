from dataclasses import dataclass
from typing import Final

from rapidfuzz import fuzz

FULL_SCORE: Final = 100.0


@dataclass(frozen=True, slots=True)
class RapidfuzzLikeness:
    def of(self, heard: str, said: str, /) -> float:
        return fuzz.ratio(heard, said) / FULL_SCORE

    def inside(self, heard: str, said: str, /) -> float:
        return fuzz.partial_ratio(heard, said) / FULL_SCORE
