from typing import TYPE_CHECKING

from voice_bridge.features.speaking.abilities.relay_tools.domain.captured import audible, whole

if TYPE_CHECKING:
    from voice_bridge.features.speaking.abilities.relay_tools.domain.ports import Capture, Speaker


async def relay_tools(capture: Capture, speaker: Speaker) -> None:
    rest = b""

    def hear(chunk: bytes) -> None:
        nonlocal rest
        pcm, rest = whole(rest, chunk)
        if audible(pcm):
            speaker.play(pcm)

    await capture(hear)
