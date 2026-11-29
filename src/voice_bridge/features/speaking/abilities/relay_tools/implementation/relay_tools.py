import math
from typing import TYPE_CHECKING

from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import audible, telling, whole

if TYPE_CHECKING:
    from collections.abc import Callable

    from voice_bridge.features.speaking.abilities.relay_tools.domain.ports import Capture, Sounded, Speaker


async def relay_tools(capture: Capture, speaker: Speaker, sounded: Sounded, clock: Callable[[], float]) -> None:
    rest = b""
    told_at = -math.inf

    def hear(chunk: bytes) -> None:
        nonlocal rest, told_at
        pcm, rest = whole(rest, chunk)
        if not audible(pcm):
            return
        speaker.play(pcm)
        at = clock()
        if telling(told_at, at):
            told_at = at
            sounded(at)

    await capture(hear)
