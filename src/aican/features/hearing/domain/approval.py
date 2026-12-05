import re

from aican.features.hearing.domain.noise import normalized


def approves(text: str, approvals: frozenset[str]) -> bool:
    if not approvals:
        return False
    either = "|".join(re.escape(normalized(each)) for each in approvals)
    return re.fullmatch(rf"(?:{either})(?: (?:{either}))*", normalized(text)) is not None
