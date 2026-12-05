from typing import Final

SAMPLE: Final = 2


def whole(rest: bytes, chunk: bytes) -> tuple[bytes, bytes]:
    pcm = rest + chunk
    cut = len(pcm) - len(pcm) % SAMPLE
    return pcm[:cut], pcm[cut:]


def audible(pcm: bytes) -> bool:
    return any(pcm)
