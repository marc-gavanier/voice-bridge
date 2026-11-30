from dataclasses import dataclass
from typing import TYPE_CHECKING

from voice_bridge.features.recording.domain.take import Cut, Sound, Take, advance

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Callable

    from voice_bridge.features.recording.abilities.record.domain.ports import Takes


@dataclass(frozen=True, slots=True, kw_only=True)
class Recorder:
    takes: Takes
    cut: Cut


async def record(recorder: Recorder, ticks: AsyncIterable[Sound | None], clock: Callable[[], float]) -> None:
    ongoing: tuple[Take, ...] = ()
    async for tick in ticks:
        ongoing, finished = advance(ongoing, tick, clock(), recorder.cut)
        for take in finished:
            await recorder.takes.keep(take)
