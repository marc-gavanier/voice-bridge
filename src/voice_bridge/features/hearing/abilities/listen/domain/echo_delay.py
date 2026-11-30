from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Estimate:
    delay: float
    strength: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Following:
    strength: float
    agreement: float
    longest: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Followed:
    echo: float
    candidate: float | None


def started(echo: float) -> Followed:
    return Followed(echo=echo, candidate=None)


def _trusted(estimate: Estimate, rules: Following) -> bool:
    return estimate.strength >= rules.strength and rules.agreement < estimate.delay < rules.longest - rules.agreement


def _agrees(delay: float, other: float | None, agreement: float) -> bool:
    return other is not None and abs(delay - other) <= agreement


def followed(state: Followed, estimate: Estimate | None, rules: Following) -> Followed:
    if estimate is None or not _trusted(estimate, rules):
        return state
    moves = _agrees(estimate.delay, state.candidate, rules.agreement) and not _agrees(
        estimate.delay, state.echo, rules.agreement
    )
    return Followed(echo=estimate.delay if moves else state.echo, candidate=estimate.delay)


def reference_delay(echo: float, lead: float) -> float:
    return max(echo - lead, 0.0)
