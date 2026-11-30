from dataclasses import dataclass, replace

FULL = 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class DuckingRules:
    lowered: float
    drop: int
    fade: int
    quiet: int
    rise: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Ducking:
    rules: DuckingRules
    level: float
    speaker: bool
    quiet_for: int


def unducked(rules: DuckingRules) -> Ducking:
    return Ducking(rules=rules, level=FULL, speaker=False, quiet_for=0)


def heard(ducking: Ducking, *, talking: bool) -> Ducking:
    return replace(ducking, speaker=talking)


def _fallen(level: float, samples: int, rules: DuckingRules) -> float:
    dropped = max(min(level, rules.lowered), level - samples * (FULL - rules.lowered) / rules.drop)
    left = samples - (level - dropped) * rules.drop / (FULL - rules.lowered)
    return max(0.0, dropped - left * rules.lowered / rules.fade)


def _risen(ducking: Ducking, samples: int) -> Ducking:
    rules = ducking.rules
    quiet_for = ducking.quiet_for + samples
    rising = min(samples, max(0, quiet_for - rules.quiet))
    return replace(ducking, quiet_for=quiet_for, level=min(FULL, ducking.level + rising / rules.rise))


def duck(ducking: Ducking, *, voice: bool, samples: int) -> Ducking:
    if voice or ducking.speaker:
        return replace(ducking, quiet_for=0, level=_fallen(ducking.level, samples, ducking.rules))
    return _risen(ducking, samples)
