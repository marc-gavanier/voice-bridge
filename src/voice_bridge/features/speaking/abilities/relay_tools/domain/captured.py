from typing import Final

SAMPLE: Final = 2
TOLD_EVERY: Final = 0.25


def whole(rest: bytes, chunk: bytes) -> tuple[bytes, bytes]:
    pcm = rest + chunk
    cut = len(pcm) - len(pcm) % SAMPLE
    return pcm[:cut], pcm[cut:]


def audible(pcm: bytes) -> bool:
    return any(pcm)


def telling(told_at: float, at: float) -> bool:
    return at - told_at >= TOLD_EVERY
