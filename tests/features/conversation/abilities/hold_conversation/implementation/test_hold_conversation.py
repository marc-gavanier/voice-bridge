from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace

import anyio
import pytest
from anyio import wait_all_tasks_blocked
from anyio.abc import ObjectReceiveStream
from anyio.streams.memory import MemoryObjectSendStream

from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.domain.ports import (
    Acknowledgement,
    Voice,
    VoiceLostWarning,
    VoiceStartingNotice,
)
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.turn_taking import (
    AgentsChanged,
    Asked,
    AssistantBusy,
    AssistantIdle,
    CutAsked,
    Event,
    NotificationAsked,
    Ordering,
    Rebuilt,
    Recording,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    Transcribed,
    VoiceDetected,
    VoiceLoading,
    VoiceReady,
)
from aican.features.conversation.domain.turn_trace import (
    Acknowledged,
    Counted,
    FinishedTurn,
    Forwarded,
    Report,
    Span,
    Understood,
)


def plain_words(text: str, *, at: float) -> Transcribed:
    return Transcribed(ordered=None, text=text, at=at, noise=False, stops=False, answered=False, approving=False)


pytestmark = pytest.mark.anyio

LATER = 100.0
SOUND = b"\x01\x00" * 4800
QUESTION_CLIP = b"\x02\x00" * 480
STATEMENT_CLIP = b"\x03\x00" * 480
MUSIC = b"\x04\x00" * 480
FADE = b"\x05\x00" * 48
ANNOUNCEMENT_CLIP = b"\x06\x00" * 480
RECORDED = b"\x07\x00" * 4800
WARNING_CLIP = b"\x08\x00" * 480
SOUND_DURATION = 0.1
REBUILT_SOUND = b"\x09\x00" * 4800
LATEST_SOUND = b"\x0a\x00" * 4800


@dataclass(frozen=True)
class StreamedSpeaker:
    played: MemoryObjectSendStream[bytes]

    def play(self, pcm: bytes) -> None:
        self.played.send_nowait(pcm)

    def stop(self) -> None:
        self.played.send_nowait(b"")


@dataclass(frozen=True)
class Diary:
    said: MemoryObjectSendStream[tuple[str, float]]

    def __call__(self, sentence: str, at: float, /) -> None:
        self.said.send_nowait((sentence, at))


@dataclass(frozen=True)
class Refusals:
    refused: MemoryObjectSendStream[str]

    def __call__(self) -> None:
        self.refused.send_nowait("refused")


NEWS = NewsWording(
    cut_while_talking="Cut while talking.",
    cut_while_silent="Cut while silent.",
    notification_said="Said a {kind}.",
    notification_missed="Missed a {kind}.",
)
NOTIFICATION_CLIP = b"\x09\x00" * 480


async def notification_voiced(sentence: str) -> bytes | None:
    return None if sentence.startswith("Silent") else NOTIFICATION_CLIP


@dataclass(frozen=True)
class FakeMusic:
    played: MemoryObjectSendStream[bytes]
    sound: bytes = MUSIC
    fading: bytes = FADE

    async def __call__(self) -> None:
        self.played.send_nowait(self.sound)

    def fade(self) -> None:
        self.played.send_nowait(self.fading)


@dataclass(frozen=True)
class Clips:
    question: tuple[str, bytes] | None
    statement: tuple[str, bytes] | None

    async def __call__(self, words: str) -> tuple[str, bytes] | None:
        return self.question if words.endswith("?") else self.statement


READY = Clips(question=("Let me see.", QUESTION_CLIP), statement=("All right.", STATEMENT_CLIP))
NOT_READY = Clips(question=None, statement=None)


QUESTION = Understood(route="question", ranking=(("question", 0.8), ("idea", 0.3)), fallback=None)
NOTHING = Understood(route=None, ranking=(("idea", 0.2),), fallback=None)


def understood(words: str) -> Understood:
    return QUESTION if words.endswith("?") else NOTHING


ANNOUNCED_SENTENCES = {2: "Two at work."}


def announced(at_work: int) -> tuple[str, bytes] | None:
    sentence = ANNOUNCED_SENTENCES.get(at_work)
    return None if sentence is None else (sentence, ANNOUNCEMENT_CLIP)


def warned() -> tuple[str, bytes] | None:
    return ("The voice is lost.", WARNING_CLIP)


def no_warning_ready() -> tuple[str, bytes] | None:
    return None


STARTING_CLIP = b"\x0b\x00" * 480
STARTUP_MUSIC = b"\x0c\x00" * 480
STARTUP_FADE = b"\x0d\x00" * 48


def starting_noticed() -> tuple[str, bytes] | None:
    return ("The voice is starting.", STARTING_CLIP)


def no_starting_notice() -> tuple[str, bytes] | None:
    return None


type Hear = Callable[[bytes], Awaitable[None]]


async def voiced(sentence: str, hear: Hear) -> bool:
    if sentence.startswith("Silent"):
        return False
    await hear(SOUND)
    return True


async def recorded(path: str, hear: Hear) -> bool:
    if path.endswith("missing.wav"):
        return False
    await hear(RECORDED)
    return True


def voiced_with(sound: bytes) -> Voice:
    async def voiced(_sentence: str, hear: Hear) -> bool:
        await hear(sound)
        return True

    return voiced


async def voiced_in_pieces(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    await hear(sentence.encode())
    return True


async def broken_after_a_piece(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    return not sentence.startswith("Broken")


async def hanging_after_a_piece(sentence: str, hear: Hear) -> bool:
    await hear(SOUND)
    await anyio.Event().wait()
    await hear(sentence.encode())
    return True


@dataclass(frozen=True)
class Voices:
    voice: Voice = voiced
    warning: VoiceLostWarning = no_warning_ready
    ready: bool = True
    starting: VoiceStartingNotice = starting_noticed


SPOKEN = Voices()
WARNED = Voices(warning=warned)
LOADING = Voices(ready=False)
LOADING_UNRECORDED = Voices(ready=False, starting=no_starting_notice)


NOT_RUNNING = "Player is not running"


@dataclass(frozen=True)
class FakeOrders:
    ran: list[str]

    async def run(self, words: str, /) -> str | None:
        self.ran.append(words)
        return NOT_RUNNING if words.startswith("Broken") else None


@dataclass(frozen=True)
class FakeAssistant:
    prompts: MemoryObjectSendStream[Prompt]
    told: MemoryObjectSendStream[str]
    closed: MemoryObjectSendStream[float]
    started: float

    async def prompt(self, prompt: Prompt) -> None:
        await self.prompts.send(prompt)

    async def tell(self, text: str) -> None:
        await self.told.send(text)

    async def close(self) -> None:
        await self.closed.send(anyio.current_time() - self.started)


@dataclass(frozen=True)
class Talk:
    say: MemoryObjectSendStream[Event]
    played: ObjectReceiveStream[bytes]
    clips: ObjectReceiveStream[bytes]
    forwarded: ObjectReceiveStream[Prompt]
    left: ObjectReceiveStream[float]
    reports: list[Report]
    said: ObjectReceiveStream[tuple[str, float]]
    told: ObjectReceiveStream[str]
    refused: ObjectReceiveStream[str]
    ran: list[str]
    mouth: Mouth
    rebuild: MemoryObjectSendStream[Mouth]


@asynccontextmanager
async def talking(
    acknowledgement: Acknowledgement = READY,
    *,
    music: bool = True,
    settle: float = 0.0,
    voices: Voices = SPOKEN,
    unanswered: tuple[str, ...] = (),
) -> AsyncGenerator[Talk]:
    say, events = anyio.create_memory_object_stream[Event](100)
    played_in, played_out = anyio.create_memory_object_stream[bytes](100)
    clips_in, clips_out = anyio.create_memory_object_stream[bytes](100)
    forwarded_in, forwarded_out = anyio.create_memory_object_stream[Prompt](100)
    left_in, left_out = anyio.create_memory_object_stream[float](100)
    said_in, said_out = anyio.create_memory_object_stream[tuple[str, float]](100)
    told_in, told_out = anyio.create_memory_object_stream[str](100)
    refused_in, refused_out = anyio.create_memory_object_stream[str](100)
    ran: list[str] = []
    rebuild, rebuilds = anyio.create_memory_object_stream[Mouth](100)
    reports: list[Report] = []
    assistant = FakeAssistant(prompts=forwarded_in, told=told_in, closed=left_in, started=anyio.current_time())
    hold_music = FakeMusic(played=played_in)

    mouth = Mouth(
        voice=voices.voice,
        recordings=recorded,
        speaker=StreamedSpeaker(played_in),
        clip_speaker=StreamedSpeaker(clips_in),
        assistant=assistant,
        rate=48000,
        clock=lambda: 0.0,
        acknowledgement=acknowledgement,
        understood=understood,
        announcement=announced,
        voice_lost=voices.warning,
        settle=settle,
        hold_music=hold_music if music else None,
        hold_music_delay=0.0,
        unanswered=unanswered,
        unanswered_after=0.0,
        telemetry=reports.append,
        said_aloud=Diary(said_in),
        refuse_tools=Refusals(refused_in),
        news=NEWS,
        notification_voice=notification_voiced,
        orders=FakeOrders(ran),
        voice_ready=voices.ready,
        voice_starting=voices.starting,
        startup_music=FakeMusic(played=played_in, sound=STARTUP_MUSIC, fading=STARTUP_FADE) if music else None,
    )
    emit = say.clone()
    async with (
        say,
        emit,
        events,
        played_in,
        played_out,
        clips_in,
        clips_out,
        forwarded_in,
        forwarded_out,
        left_in,
        left_out,
        said_in,
        said_out,
        told_in,
        told_out,
        refused_in,
        refused_out,
        rebuild,
        rebuilds,
        anyio.create_task_group() as tasks,
    ):
        _ = tasks.start_soon(hold_conversation, mouth, events, emit, rebuilds)
        yield Talk(
            say=say,
            played=played_out,
            clips=clips_out,
            forwarded=forwarded_out,
            left=left_out,
            reports=reports,
            said=said_out,
            told=told_out,
            refused=refused_out,
            ran=ran,
            mouth=mouth,
            rebuild=rebuild,
        )
        tasks.cancel_scope.cancel()


async def test_an_asked_sentence_is_played() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_sentence_is_said_aloud_from_when_its_voice_plays() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        with anyio.fail_after(1):
            said = await talk.said.receive()
    assert said == ("Hello.", 0.0)


async def test_the_acknowledgement_played_is_said_aloud() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        said = await talk.said.receive()
    assert said == ("All right.", 0.0)


async def test_the_announcement_played_is_said_aloud() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2))
        said = await talk.said.receive()
    assert said == ("Two at work.", 0.0)


async def test_the_warning_that_the_voice_is_lost_is_said_aloud() -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.",), ending=False))
        said = await talk.said.receive()
    assert said == ("The voice is lost.", 0.0)


CLIP_DURATION = 0.01


async def test_a_reply_after_an_acknowledgement_is_said_aloud_from_its_end() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        _ = await talk.said.receive()
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        said = await talk.said.receive()
    assert said == ("Hello.", CLIP_DURATION)


async def test_a_reply_after_an_announcement_is_said_aloud_from_its_end() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2))
        _ = await talk.said.receive()
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        said = await talk.said.receive()
    assert said == ("Hello.", CLIP_DURATION)


async def test_a_sentence_after_the_warning_that_the_voice_is_lost_is_said_aloud_from_its_end() -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.", "Spoken sentence."), ending=False))
        _ = await talk.said.receive()
        said = await talk.said.receive()
    assert said == ("Spoken sentence.", CLIP_DURATION)


async def test_a_recording_is_played_as_its_file_is_read() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=(Recording(name="Silent sample.wav", path="/clips/Silent sample.wav"),), ending=False)
        )
        played = await talk.clips.receive()
    assert played == RECORDED


async def test_a_recording_that_can_no_longer_be_read_is_skipped_for_the_next_sentence() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=(Recording(name="missing.wav", path="/clips/missing.wav"), "After."), ending=False)
        )
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_recording_is_played_after_the_sentence_before_it() -> None:
    async with talking() as talk:
        await talk.say.send(
            Asked(sentences=("Listen.", Recording(name="sample.wav", path="/clips/sample.wav")), ending=False)
        )
        played = (await talk.played.receive(), await talk.clips.receive())
    assert played == (SOUND, RECORDED)


async def test_a_sentence_without_voice_is_skipped_for_the_next_one() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.", "Spoken sentence."), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_sentence_without_voice_plays_the_warning_that_the_voice_is_lost() -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.",), ending=False))
        played = await talk.played.receive()
    assert played == WARNING_CLIP


async def test_the_warning_that_the_voice_is_lost_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with talking(voices=WARNED) as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.",), ending=False))
        _ = await talk.played.receive()
    assert "the voice is lost, warned with 'The voice is lost.'" in caplog.text


async def test_a_lost_voice_without_a_warning_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Silent sentence.", "Spoken sentence."), ending=False))
        _ = await talk.played.receive()
    assert "the voice is lost and no warning is ready to say so" in caplog.text


async def test_a_transcript_is_prompted_to_the_assistant() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(
        text="How far along are you?", interrupted=False, acknowledgement="Let me see.", failure=None
    )


async def test_the_assistant_learns_the_acknowledgement_that_is_played_after_its_words() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        announced = (await talk.forwarded.receive()).acknowledgement
        played = await talk.played.receive()
    assert (announced, played) == ("All right.", STATEMENT_CLIP)


async def test_the_assistant_learns_nothing_when_no_clip_is_ready() -> None:
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="How far along are you?", interrupted=False, acknowledgement=None, failure=None)


async def test_the_assistant_learns_nothing_for_words_that_will_not_be_acknowledged() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        _ = await talk.forwarded.receive()
        _ = await talk.played.receive()
        await talk.say.send(plain_words("And the logs.", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="And the logs.", interrupted=False, acknowledgement=None, failure=None)


def order(text: str) -> Transcribed:
    return Transcribed(
        text=text, at=LATER, noise=False, stops=False, answered=False, approving=False, ordered=Ordering.NAMED
    )


async def test_an_order_is_run_by_the_bridge() -> None:
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        await anyio.wait_all_tasks_blocked()
    assert talk.ran == ["Player pause."]


async def test_an_order_run_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(order("Player pause."))
        await anyio.wait_all_tasks_blocked()
    assert "ran the order 'Player pause.'" in caplog.text


async def test_an_order_that_failed_reaches_the_assistant_with_what_failed() -> None:
    async with talking() as talk:
        await talk.say.send(order("Broken pause."))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(text="Broken pause.", interrupted=False, acknowledgement=None, failure=NOT_RUNNING)


async def test_words_said_in_pieces_reach_the_assistant_as_one_prompt() -> None:
    async with talking() as talk:
        talk.say.send_nowait(plain_words("I would like...", at=LATER))
        talk.say.send_nowait(plain_words("a ticket.", at=LATER))
        forwarded = await talk.forwarded.receive()
    assert forwarded == Prompt(
        text="I would like... a ticket.", interrupted=False, acknowledgement="All right.", failure=None
    )


async def test_words_joined_from_pieces_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        talk.say.send_nowait(plain_words("I would like...", at=LATER))
        talk.say.send_nowait(plain_words("a ticket.", at=LATER))
        _ = await talk.forwarded.receive()
    assert "joined 2 pieces said with pauses" in caplog.text


async def test_an_interruption_stops_the_speaker() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(VoiceDetected(at=0.0))
        played = await talk.played.receive()
    assert played == b""


async def test_a_question_is_acknowledged_with_a_question_clip() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        played = await talk.played.receive()
    assert played == QUESTION_CLIP


async def test_a_statement_is_acknowledged_with_a_statement_clip() -> None:
    async with talking() as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        played = await talk.played.receive()
    assert played == STATEMENT_CLIP


async def test_nothing_is_played_before_the_clips_are_ready() -> None:
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        await talk.say.send(SilenceLasted(ticket=0, at=0.0))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_claude_at_work_plays_the_hold_music_after_its_reply() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        played = [await talk.played.receive(), await talk.played.receive()]
    assert played == [SOUND, MUSIC]


async def test_an_assistant_done_without_hold_music_stops_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(music=False) as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = await talk.played.receive()
        await anyio.sleep(SOUND_DURATION * 3)
        await talk.say.send(AssistantIdle())
        await wait_all_tasks_blocked()
    assert "hold music stopped" not in caplog.text


async def test_an_assistant_done_fades_the_hold_music_out() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = [await talk.played.receive(), await talk.played.receive()]
        await talk.say.send(AssistantIdle())
        played = await talk.played.receive()
    assert played == FADE


async def test_words_claude_code_never_answered_are_told_it_does_not_answer() -> None:
    async with talking(NOT_READY, music=False, unanswered=("Claude Code is not answering.",)) as talk:
        await talk.say.send(plain_words("How far along are you?", at=LATER))
        await talk.say.send(SilenceLasted(ticket=0, at=0.0))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_second_agent_starting_is_announced() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2))
        played = await talk.played.receive()
    assert played == ANNOUNCEMENT_CLIP


async def test_the_announcement_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=2))
        _ = await talk.played.receive()
    assert "announced 'Two at work.'" in caplog.text


async def test_an_announcement_not_ready_is_not_played() -> None:
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=3))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_an_announcement_not_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(AgentsChanged(at_work=3))
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
    assert "no announcement ready for 3 agents at work" in caplog.text


async def test_without_hold_music_claude_at_work_stays_silent() -> None:
    async with talking(music=False) as talk:
        await talk.say.send(Asked(sentences=("Looking.",), ending=False))
        await talk.say.send(AssistantBusy(at=0.0))
        _ = await talk.played.receive()
        await anyio.sleep(SOUND_DURATION)
        await wait_all_tasks_blocked()
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = await talk.played.receive()
    assert played == SOUND


async def test_a_goodbye_closes_the_session_once_its_voice_has_played() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("See you tomorrow.",), ending=True))
        played = await talk.played.receive()
        waited = await talk.left.receive()
    assert (played, waited >= SOUND_DURATION) == (SOUND, True)


async def test_the_silence_already_kept_since_the_end_of_the_voice_is_not_waited_again() -> None:
    async with talking(settle=60.0) as talk:
        await talk.say.send(SpeechEnded(at=-60.0))
        await talk.say.send(plain_words("Hello.", at=LATER))
        with anyio.fail_after(1):
            forwarded = await talk.forwarded.receive()
    assert forwarded.text == "Hello."


async def reported_after(*events: Event) -> list[Report]:
    async with talking() as talk:
        for event in events:
            await talk.say.send(event)
        await wait_all_tasks_blocked()
    return talk.reports


async def test_a_dismissed_sound_is_reported_at_once() -> None:
    assert await reported_after(SoundDismissed()) == [Counted(name="sound dismissed")]


def forwarded_reports(reports: list[Report]) -> list[Report]:
    return [report for report in reports if isinstance(report, Forwarded | Acknowledged)]


def finished_reports(reports: list[Report]) -> list[Report]:
    return [report for report in reports if isinstance(report, FinishedTurn)]


async def test_a_forwarded_utterance_is_reported_with_what_was_understood_and_its_acknowledgement() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0),
        plain_words("Where are we?", at=LATER),
    )
    assert forwarded_reports(reports)[0] == Forwarded(
        text="Where are we?",
        interrupted=False,
        understood=QUESTION,
        acknowledgement="Let me see.",
        voice_end=0.0,
        at=0.0,
    )


async def test_the_acknowledgement_played_is_reported_with_the_words_it_answers() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0),
        plain_words("Where are we?", at=LATER),
    )
    assert forwarded_reports(reports)[1:] == [Acknowledged(sentence="Let me see.", words="Where are we?", at=0.0)]


async def test_an_utterance_without_a_clip_ready_is_reported_without_acknowledgement() -> None:
    async with talking(NOT_READY) as talk:
        await talk.say.send(plain_words("The repository is clean.", at=LATER))
        _ = await talk.forwarded.receive()
    assert forwarded_reports(talk.reports) == [
        Forwarded(
            text="The repository is clean.",
            interrupted=False,
            understood=NOTHING,
            acknowledgement=None,
            voice_end=0.0,
            at=0.0,
        )
    ]


async def test_the_turn_under_way_is_reported_when_the_conversation_ends() -> None:
    reports = await reported_after(
        SpeechEnded(at=0.0),
        plain_words("Hello.", at=LATER),
        SilenceLasted(ticket=0, at=0.0),
    )
    assert finished_reports(reports) == [
        FinishedTurn(
            start=0.0,
            end=0.0,
            steps=(
                Span(name="end of turn", start=0.0, end=0.0, attributes=()),
                Span(name="transcription", start=0.0, end=0.0, attributes=()),
                Span(name="settle", start=0.0, end=0.0, attributes=()),
            ),
            interrupted=False,
            response=None,
        )
    ]


async def test_each_piece_of_a_voice_is_played_as_it_arrives() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces)) as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        played = (await talk.played.receive(), await talk.played.receive())
    assert played == (SOUND, b"Hello.")


async def test_the_next_sentence_follows_the_whole_voice_of_the_one_before() -> None:
    async with talking(voices=Voices(voice=voiced_in_pieces)) as talk:
        await talk.say.send(Asked(sentences=("One.", "Two."), ending=False))
        played = (
            await talk.played.receive(),
            await talk.played.receive(),
            await talk.played.receive(),
            await talk.played.receive(),
        )
    assert played == (SOUND, b"One.", SOUND, b"Two.")


async def test_a_voice_broken_after_a_piece_moves_on_to_the_next_sentence() -> None:
    async with talking(voices=Voices(voice=broken_after_a_piece)) as talk:
        await talk.say.send(Asked(sentences=("Broken sentence.", "Spoken sentence."), ending=False))
        played = (await talk.played.receive(), await talk.played.receive())
    assert played == (SOUND, SOUND)


async def test_an_interruption_cancels_the_voice_still_arriving(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking(voices=Voices(voice=hanging_after_a_piece)) as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(VoiceDetected(at=0.0))
        _ = await talk.played.receive()
        await wait_all_tasks_blocked()
    assert "synthesis 0 cancelled" in caplog.text


async def test_the_first_audio_of_a_sentence_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await wait_all_tasks_blocked()
    assert "first audio in 0.00 s: 'Hello.'" in caplog.text


async def test_the_whole_voice_of_a_sentence_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await wait_all_tasks_blocked()
    assert "voice in 0.00 s for 0.1 s of speech: 'Hello.'" in caplog.text


async def test_a_cut_stops_what_the_bridge_plays() -> None:
    async with talking() as talk:
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        _ = await talk.played.receive()
        await talk.say.send(CutAsked(at=0.0))
        stopped = await talk.played.receive()
    assert stopped == b""


async def test_a_cut_refuses_the_assistant_s_tools() -> None:
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        refused = await talk.refused.receive()
    assert refused == "refused"


async def test_a_cut_tells_the_assistant_what_was_cut_in_the_words_of_the_language() -> None:
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        told = await talk.told.receive()
    assert told == "Cut while silent."


async def test_a_cut_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(CutAsked(at=0.0))
        _ = await talk.told.receive()
    assert "cut off by a local program: tools refused until the next message" in caplog.text


async def test_a_notification_asked_while_all_is_silent_is_played() -> None:
    async with talking() as talk:
        await talk.say.send(NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER))
        played = await talk.played.receive()
    assert played == NOTIFICATION_CLIP


async def test_a_notification_played_is_said_aloud() -> None:
    async with talking() as talk:
        await talk.say.send(NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER))
        said = await talk.said.receive()
    assert said == ("Your tea is ready.", 0.0)


async def test_the_assistant_is_told_the_kind_of_a_notification_said() -> None:
    async with talking() as talk:
        await talk.say.send(NotificationAsked(sentence="Your tea is ready.", kind="timer", expires_after=LATER))
        told = await talk.told.receive()
    assert told == "Said a timer."


async def test_the_assistant_is_told_of_a_notification_that_could_not_be_voiced() -> None:
    async with talking() as talk:
        await talk.say.send(NotificationAsked(sentence="Silent tea.", kind="timer", expires_after=LATER))
        told = await talk.told.receive()
    assert told == "Missed a timer."


async def test_the_assistant_is_told_of_a_notification_that_expired_before_a_pause() -> None:
    async with talking() as talk:
        await talk.say.send(VoiceDetected(at=0.0))
        await talk.say.send(NotificationAsked(sentence="Your tea is ready.", kind="task", expires_after=0.0))
        told = await talk.told.receive()
    assert told == "Missed a task."


async def test_a_notification_that_could_not_be_voiced_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    async with talking() as talk:
        await talk.say.send(NotificationAsked(sentence="Silent tea.", kind="timer", expires_after=LATER))
        _ = await talk.told.receive()
    assert "the notification 'Silent tea.' could not be voiced" in caplog.text


async def played_after_rebuilding(*rebuilt: bytes) -> bytes:
    async with talking() as talk:
        for sound in rebuilt:
            await talk.rebuild.send(replace(talk.mouth, voice=voiced_with(sound)))
        await talk.say.send(Rebuilt())
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        return await talk.played.receive()


async def test_a_rebuilt_voice_says_the_next_reply() -> None:
    assert await played_after_rebuilding(REBUILT_SOUND) == REBUILT_SOUND


async def test_the_latest_rebuilt_voice_is_taken() -> None:
    assert await played_after_rebuilding(REBUILT_SOUND, LATEST_SOUND) == LATEST_SOUND


async def test_a_rebuild_with_no_new_voice_keeps_the_running_one() -> None:
    assert await played_after_rebuilding() == SOUND


async def test_taking_a_rebuilt_voice_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await played_after_rebuilding(REBUILT_SOUND)
    assert "the rebuilt voice, clips and hold music are taken between turns" in caplog.text


async def played_after_the_rebuilds_end() -> bytes:
    async with talking() as talk:
        await talk.rebuild.aclose()
        await talk.say.send(Rebuilt())
        await talk.say.send(Asked(sentences=("Hello.",), ending=False))
        return await talk.played.receive()


async def test_a_rebuild_after_the_rebuilds_ended_keeps_the_running_voice() -> None:
    assert await played_after_the_rebuilds_end() == SOUND


async def test_the_notice_that_the_voice_is_starting_is_said_aloud() -> None:
    async with talking(voices=LOADING) as talk:
        await talk.say.send(VoiceLoading())
        said = await talk.said.receive()
    assert said == ("The voice is starting.", 0.0)


async def test_the_startup_music_plays_after_the_notice_that_the_voice_is_starting() -> None:
    async with talking(voices=LOADING) as talk:
        await talk.say.send(VoiceLoading())
        played = [await talk.played.receive(), await talk.played.receive()]
    assert played == [STARTING_CLIP, STARTUP_MUSIC]


async def test_the_startup_music_plays_alone_before_any_notice_is_recorded() -> None:
    async with talking(voices=LOADING_UNRECORDED) as talk:
        await talk.say.send(VoiceLoading())
        played = await talk.played.receive()
    assert played == STARTUP_MUSIC


async def test_the_startup_music_fades_once_the_voice_is_ready() -> None:
    async with talking(voices=LOADING_UNRECORDED) as talk:
        await talk.say.send(VoiceLoading())
        _ = await talk.played.receive()
        await talk.say.send(VoiceReady(sentences=()))
        played = await talk.played.receive()
    assert played == STARTUP_FADE


async def test_without_a_startup_music_the_voice_ready_plays_nothing_more() -> None:
    async with talking(voices=LOADING_UNRECORDED, music=False) as talk:
        await talk.say.send(VoiceLoading())
        await talk.say.send(VoiceReady(sentences=("Ready to start.",)))
        played = await talk.played.receive()
    assert played == SOUND


async def test_words_heard_before_the_voice_is_ready_are_dropped_without_an_acknowledgement() -> None:
    async with talking(voices=LOADING) as talk:
        await talk.say.send(plain_words("Where are we?", at=LATER))
        await talk.say.send(VoiceLoading())
        said = await talk.said.receive()
    assert said == ("The voice is starting.", 0.0)
