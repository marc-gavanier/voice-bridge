from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from functools import partial

import anyio
import pytest

from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome, PhraseRules
from voice_bridge.features.speaking.abilities.acknowledge.domain.ports import Draw
from voice_bridge.features.speaking.abilities.acknowledge.implementation.acknowledge import (
    Clip,
    Clips,
    Phrased,
    record_acknowledgements,
)

SOUND = b"\x01\x00" * 480
POOLS = (("Let me see.", "Good question."), ("Silent.",), ("Alright.", "Silent."), ("Let me see.", "Fine."))


def first(pool: Sequence[str]) -> str:
    return pool[0]


DRAW_FIRST: Draw = first


def kind(words: str) -> int | None:
    if words.endswith("?"):
        return 0
    if words.startswith("Hmm"):
        return 3
    return 1 if words.startswith("No") else None


async def voiced(sentence: str) -> bytes | None:
    return None if sentence.startswith("Silent") else SOUND


async def recorded() -> Clips:
    clips = Clips(kind=kind, draw=DRAW_FIRST)
    await record_acknowledgements(clips, voiced, POOLS)
    return clips


@pytest.mark.anyio
async def test_no_clip_is_chosen_before_they_are_recorded() -> None:
    assert await Clips(kind=kind, draw=DRAW_FIRST)("Where are we?") is None


@pytest.mark.anyio
async def test_the_kind_of_the_words_chooses_the_pool() -> None:
    assert await (await recorded())("Where are we?") == ("Let me see.", SOUND)


@pytest.mark.anyio
async def test_words_of_no_kind_get_the_last_pool() -> None:
    assert await (await recorded())("The repository is clean.") == ("Let me see.", SOUND)


@pytest.mark.anyio
async def test_without_a_kind_every_words_get_the_last_pool() -> None:
    clips = Clips(draw=DRAW_FIRST)
    await record_acknowledgements(clips, voiced, POOLS)
    assert await clips("Where are we?") == ("Let me see.", SOUND)


@pytest.mark.anyio
async def test_a_kind_without_any_voiced_clip_plays_nothing() -> None:
    assert await (await recorded())("No, it is fine.") is None


@pytest.mark.anyio
async def test_the_same_clip_is_not_played_twice_in_a_row() -> None:
    clips = await recorded()
    _ = await clips("Where are we?")
    assert await clips("And now?") == ("Good question.", SOUND)


@pytest.mark.anyio
async def test_the_same_clip_is_not_played_twice_in_a_row_from_two_pools() -> None:
    clips = await recorded()
    _ = await clips("Where are we?")
    assert await clips("Hmm, I see.") == ("Fine.", SOUND)


@pytest.mark.anyio
async def test_the_first_clip_is_not_the_sentence_said_before_it() -> None:
    clips = Clips(kind=kind, draw=DRAW_FIRST, last="Let me see.")
    await record_acknowledgements(clips, voiced, POOLS)
    assert await clips("Where are we?") == ("Good question.", SOUND)


@pytest.mark.anyio
async def test_a_sentence_without_voice_is_left_out() -> None:
    assert (await recorded()).pools[2] == {"Alright.": SOUND}


RULES = PhraseRules(most_words=4, forbidden=(r"\bI will\b",))
ROUTED = "Stop now."
PATIENT = 5.0


@dataclass(slots=True)
class Writer:
    phrases: dict[str, str | None]
    asked: list[str] = field(default_factory=list)
    release: anyio.Event = field(default_factory=anyio.Event)
    held: frozenset[str] = frozenset()

    async def __call__(self, words: str, /) -> str | None:
        self.asked.append(words)
        if words in self.held:
            await self.release.wait()
        return self.phrases.get(words, "Go on.")


def routed_words(words: str) -> bool:
    return words == ROUTED


@asynccontextmanager
async def phrasing(writer: Writer, *, wait: float = PATIENT) -> AsyncGenerator[tuple[Phrased, list[PhraseOutcome]]]:
    told: list[PhraseOutcome] = []
    async with anyio.create_task_group() as tasks:
        yield (
            Phrased(
                phrase=writer,
                voice=voiced,
                rules=RULES,
                routed=routed_words,
                wait=wait,
                clock=anyio.current_time,
                tasks=tasks,
                told=told.append,
            ),
            told,
        )
        writer.release.set()


def phrased_clips(phrased: Phrased, clips: Clips) -> Callable[[str], Awaitable[Clip | None]]:
    return partial(phrased.acknowledge, clips=clips)


@pytest.mark.anyio
async def test_a_written_phrase_is_played_with_its_voice() -> None:
    async with phrasing(Writer({"Where are we?": "Let me think."})) as (phrased, _):
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me think.", SOUND)


@pytest.mark.anyio
async def test_a_written_phrase_is_told_with_its_source_and_delays() -> None:
    async with phrasing(Writer({"Where are we?": "Let me think."})) as (phrased, told):
        _ = await phrased_clips(phrased, await recorded())("Where are we?")
    assert (told[0].source, told[0].sentence, told[0].reason) == ("phrased", "Let me think.", None)


@pytest.mark.anyio
async def test_a_written_phrase_tells_how_long_writing_and_voicing_took() -> None:
    async with phrasing(Writer({})) as (phrased, told):
        _ = await phrased_clips(phrased, await recorded())("Where are we?")
    assert told[0].phrasing is not None
    assert told[0].voicing is not None


@pytest.mark.anyio
async def test_words_anticipated_are_written_once() -> None:
    writer = Writer({})
    async with phrasing(writer) as (phrased, _):
        phrased.anticipate("Where are we?")
        phrased.anticipate("Where are we?")
        _ = await phrased_clips(phrased, await recorded())("Where are we?")
    assert writer.asked == ["Where are we?"]


@pytest.mark.anyio
async def test_words_anticipated_but_never_acknowledged_are_forgotten() -> None:
    writer = Writer({})
    async with phrasing(writer) as (phrased, _):
        phrased.anticipate("Where")
        _ = await phrased_clips(phrased, await recorded())("Where are we?")
        _ = await phrased_clips(phrased, await recorded())("Where")
    assert writer.asked == ["Where", "Where are we?", "Where"]


@pytest.mark.anyio
async def test_a_phrase_too_late_gives_way_to_the_router() -> None:
    writer = Writer({}, held=frozenset({"Where are we?"}))
    async with phrasing(writer, wait=0.01) as (phrased, _):
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me see.", SOUND)


@pytest.mark.anyio
async def test_a_phrase_too_late_is_told_as_late() -> None:
    writer = Writer({}, held=frozenset({"Where are we?"}))
    async with phrasing(writer, wait=0.01) as (phrased, told):
        _ = await phrased_clips(phrased, await recorded())("Where are we?")
    assert (told[0].source, told[0].sentence, told[0].reason) == ("routed", "Let me see.", "late")


@pytest.mark.anyio
async def test_a_refused_phrase_gives_way_to_the_router_and_tells_why() -> None:
    async with phrasing(Writer({"Where are we?": "I will check where we are."})) as (phrased, told):
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me see.", SOUND)
    assert told[0].reason == "too long"


@pytest.mark.anyio
async def test_no_phrase_gives_way_to_the_router() -> None:
    async with phrasing(Writer({"Where are we?": None})) as (phrased, told):
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me see.", SOUND)
    assert told[0].reason == "no phrase"


@pytest.mark.anyio
async def test_a_phrase_without_voice_gives_way_to_the_router() -> None:
    async with phrasing(Writer({"Where are we?": "Silent, sure."})) as (phrased, told):
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me see.", SOUND)
    assert told[0].reason == "unvoiced"


@pytest.mark.anyio
async def test_words_the_router_keeps_are_never_written() -> None:
    writer = Writer({})
    async with phrasing(writer) as (phrased, told):
        phrased.anticipate(ROUTED)
        _ = await phrased_clips(phrased, await recorded())(ROUTED)
    assert (writer.asked, told[0].reason) == ([], "kept by the router")


@pytest.mark.anyio
async def test_a_closed_phrasing_leaves_every_acknowledgement_to_the_router() -> None:
    writer = Writer({})
    async with phrasing(writer) as (phrased, told):
        phrased.closed = True
        phrased.anticipate("Where are we?")
        assert await phrased_clips(phrased, await recorded())("Where are we?") == ("Let me see.", SOUND)
    assert (writer.asked, told[0].reason) == ([], "closed")


@pytest.mark.anyio
async def test_the_router_does_not_repeat_a_phrase_just_played() -> None:
    clips = await recorded()
    async with phrasing(Writer({"Where are we?": "Let me see."})) as (phrased, _):
        _ = await phrased_clips(phrased, clips)("Where are we?")
    assert await clips("And now?") == ("Good question.", SOUND)


@pytest.mark.anyio
async def test_the_same_phrase_is_not_played_twice_in_a_row() -> None:
    clips = await recorded()
    async with phrasing(Writer({})) as (phrased, told):
        _ = await phrased_clips(phrased, clips)("Where are we?")
        _ = await phrased_clips(phrased, clips)("And now?")
    assert told[1].reason == "repeated"
