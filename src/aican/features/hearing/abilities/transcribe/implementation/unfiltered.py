from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Unfiltered:
    def said(self, _sentence: str, _at: float, /) -> None:
        return None

    def __call__(self, _text: str, /) -> bool:
        return False
