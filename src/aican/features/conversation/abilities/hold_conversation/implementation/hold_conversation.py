import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, assert_never

import anyio

from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.conversation.abilities.hold_conversation.domain.news import told
from aican.features.conversation.domain.turn_taking import (
    Acknowledge,
    Announce,
    AnswerLasted,
    AwaitAnswer,
    AwaitExpiry,
    AwaitHold,
    AwaitSilence,
    CancelSynthesis,
    Command,
    CutOff,
    Dropped,
    Event,
    Forward,
    HoldLasted,
    Interjected,
    Leave,
    NotificationExpired,
    NotificationUnvoiced,
    NotificationVoiced,
    OrderFailed,
    Play,
    Recording,
    RefuseTools,
    RunOrder,
    Said,
    SayNotification,
    SayVoiceStarting,
    SilenceLasted,
    Spoken,
    StartHoldMusic,
    StartStartupMusic,
    StopHoldMusic,
    StopPlaying,
    StopStartupMusic,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    TakeRebuilt,
    Tell,
    Voiced,
    VoiceNotification,
    WarnVoiceLost,
    new_conversation,
    step,
)
from aican.features.conversation.domain.turn_trace import (
    NOTHING_TRACED,
    Acknowledged,
    Trace,
    close,
    forwarded,
    observe,
)
from aican.libraries.audio.pcm import duration

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable

    from anyio.abc import ObjectSendStream, TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream

    from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
    from aican.features.conversation.abilities.hold_conversation.domain.ports import (
        Acknowledgement,
        Announcement,
        Assistant,
        HoldMusic,
        Interpreter,
        NotificationVoice,
        Orders,
        Recordings,
        SaidAloud,
        Speaker,
        Telemetry,
        ToolsRefusal,
        Voice,
        VoiceLostWarning,
        VoiceStartingNotice,
    )
    from aican.features.conversation.domain.turn_trace import Report

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Mouth:
    voice: Voice
    recordings: Recordings
    speaker: Speaker
    clip_speaker: Speaker
    assistant: Assistant
    rate: int
    clock: Callable[[], float]
    acknowledgement: Acknowledgement
    understood: Interpreter
    announcement: Announcement
    voice_lost: VoiceLostWarning
    settle: float
    hold_music: HoldMusic | None
    hold_music_delay: float
    unanswered: tuple[str, ...]
    unanswered_after: float
    telemetry: Telemetry
    said_aloud: SaidAloud
    refuse_tools: ToolsRefusal
    news: NewsWording
    notification_voice: NotificationVoice
    orders: Orders
    voice_ready: bool
    voice_starting: VoiceStartingNotice
    startup_music: HoldMusic | None


@dataclass(slots=True)
class _Shell:
    rebuilds: MemoryObjectReceiveStream[Mouth]
    scopes: list[anyio.CancelScope] = field(default_factory=list)
    startup_scopes: list[anyio.CancelScope] = field(default_factory=list)
    syntheses: dict[int, anyio.CancelScope] = field(default_factory=dict)
    acknowledgement: tuple[str, bytes] | None = None
    trace: Trace = field(default=NOTHING_TRACED)


async def _voiced(mouth: Mouth, said: Said, hear: Callable[[bytes], Awaitable[None]]) -> bool:
    if isinstance(said, Recording):
        return await mouth.recordings(said.path, hear)
    return await mouth.voice(said, hear)


@dataclass(slots=True)
class _Voicing:
    started: float
    first: float | None = None
    spoken: float = 0.0


async def _synthesize(mouth: Mouth, emit: ObjectSendStream[Event], order: Synthesize) -> None:
    voicing = _Voicing(started=mouth.clock())

    async def hear(pcm: bytes) -> None:
        at, lasting = mouth.clock(), duration(pcm, mouth.rate)
        if voicing.first is None:
            voicing.first = at
            logger.info("first audio in %.2f s: %r", at - voicing.started, order.sentence)
        voicing.spoken += lasting
        await emit.send(Voiced(ticket=order.ticket, pcm=pcm, duration=lasting, at=at))

    if not await _voiced(mouth, order.sentence, hear):
        await emit.send(SynthesisFailed(ticket=order.ticket))
        return
    ready = mouth.clock()
    logger.info("voice in %.2f s for %.1f s of speech: %r", ready - voicing.started, voicing.spoken, order.sentence)
    await emit.send(Synthesized(ticket=order.ticket, at=ready))


async def _synthesize_within(
    mouth: Mouth, emit: ObjectSendStream[Event], shell: _Shell, order: Synthesize, scope: anyio.CancelScope
) -> None:
    try:
        with scope:
            await _synthesize(mouth, emit, order)
    finally:
        _ = shell.syntheses.pop(order.ticket, None)


def _start_synthesis(
    mouth: Mouth, emit: ObjectSendStream[Event], tasks: TaskGroup, shell: _Shell, order: Synthesize
) -> None:
    scope = anyio.CancelScope()
    shell.syntheses[order.ticket] = scope
    _ = tasks.start_soon(_synthesize_within, mouth, emit, shell, order, scope)


def _cancel_synthesis(shell: _Shell, order: CancelSynthesis) -> None:
    shell.syntheses.pop(order.ticket, anyio.CancelScope()).cancel()
    logger.info("synthesis %d cancelled", order.ticket)


async def _forward(mouth: Mouth, shell: _Shell, command: Forward) -> None:
    if command.pieces > 1:
        logger.info("joined %d pieces said with pauses", command.pieces)
    shell.acknowledgement = await mouth.acknowledgement(command.text) if command.acknowledging else None
    sentence = shell.acknowledgement[0] if shell.acknowledgement else None
    mouth.telemetry(forwarded(shell.trace, mouth.clock(), command, mouth.understood(command.text), sentence))
    await mouth.assistant.prompt(
        Prompt(text=command.text, interrupted=command.interrupted, acknowledgement=sentence, failure=command.failure)
    )


async def _run_order(mouth: Mouth, emit: ObjectSendStream[Event], order: RunOrder) -> None:
    failure = await mouth.orders.run(order.text)
    if failure is None:
        logger.info("ran the order %r", order.text)
        return
    logger.info("the order %r failed, the assistant takes it: %s", order.text, failure)
    await emit.send(OrderFailed(text=order.text, reason=failure, at=mouth.clock()))


def _interject(mouth: Mouth, sentence: str, pcm: bytes) -> Interjected:
    at = mouth.clock()
    mouth.speaker.play(pcm)
    mouth.said_aloud(sentence, at)
    return Interjected(duration=duration(pcm, mouth.rate), at=at)


def _acknowledge(mouth: Mouth, shell: _Shell, order: Acknowledge) -> Interjected | None:
    clip, shell.acknowledgement = shell.acknowledgement, None
    if clip is None:
        return None
    sentence, pcm = clip
    interjected = _interject(mouth, sentence, pcm)
    mouth.telemetry(Acknowledged(sentence=sentence, words=order.words, at=mouth.clock()))
    logger.info("acknowledged with %r", sentence)
    return interjected


def _announce(mouth: Mouth, order: Announce) -> Interjected | None:
    clip = mouth.announcement(order.at_work)
    if clip is None:
        logger.info("no announcement ready for %d agents at work", order.at_work)
        return None
    sentence, pcm = clip
    logger.info("announced %r", sentence)
    return _interject(mouth, sentence, pcm)


def _say_voice_starting(mouth: Mouth) -> Interjected | None:
    clip = mouth.voice_starting()
    if clip is None:
        logger.info("no recorded notice says that the voice is starting: it is recorded once the voice is ready")
        return None
    sentence, pcm = clip
    logger.info("the voice is starting, said with %r", sentence)
    return _interject(mouth, sentence, pcm)


def _warn_voice_lost(mouth: Mouth) -> Interjected | None:
    clip = mouth.voice_lost()
    if clip is None:
        logger.warning("the voice is lost and no warning is ready to say so")
        return None
    sentence, pcm = clip
    logger.warning("the voice is lost, warned with %r", sentence)
    return _interject(mouth, sentence, pcm)


async def _await_silence(mouth: Mouth, emit: ObjectSendStream[Event], order: AwaitSilence) -> None:
    wait = order.lasting if order.until is None else order.until - mouth.clock()
    await anyio.sleep(max(0.0, wait))
    await emit.send(SilenceLasted(ticket=order.ticket, at=mouth.clock()))


async def _await_hold(emit: ObjectSendStream[Event], order: AwaitHold) -> None:
    await anyio.sleep(order.after)
    await emit.send(HoldLasted(ticket=order.ticket))


async def _await_answer(emit: ObjectSendStream[Event], order: AwaitAnswer) -> None:
    await anyio.sleep(order.after)
    await emit.send(AnswerLasted(ticket=order.ticket))


async def _await_expiry(emit: ObjectSendStream[Event], order: AwaitExpiry) -> None:
    await anyio.sleep(order.after)
    await emit.send(NotificationExpired(ticket=order.ticket))


async def _voice_notification(mouth: Mouth, emit: ObjectSendStream[Event], order: VoiceNotification) -> None:
    pcm = await mouth.notification_voice(order.sentence)
    if pcm is None:
        logger.warning("the notification %r could not be voiced", order.sentence)
        await emit.send(NotificationUnvoiced(ticket=order.ticket))
        return
    logger.info("notification voiced: %r", order.sentence)
    await emit.send(NotificationVoiced(ticket=order.ticket, pcm=pcm))


async def _leave(mouth: Mouth, order: Leave) -> None:
    await anyio.sleep(max(0.0, order.until - mouth.clock()))
    logger.info("leaving: the goodbye has been said")
    await mouth.assistant.close()


async def _play_music(music: HoldMusic, scopes: list[anyio.CancelScope], *, task_status: TaskStatus[None]) -> None:
    with anyio.CancelScope() as scope:
        scopes.append(scope)
        task_status.started()
        await music()


async def _start_music(music: HoldMusic | None, scopes: list[anyio.CancelScope], tasks: TaskGroup) -> None:
    if music is not None:
        await tasks.start(_play_music, music, scopes)


def _stop_music(music: HoldMusic | None, scopes: list[anyio.CancelScope], name: str) -> None:
    if music is None or not scopes:
        return
    for scope in scopes:
        scope.cancel()
    scopes.clear()
    music.fade()
    logger.info("%s stopped", name)


async def _music(
    mouth: Mouth,
    shell: _Shell,
    tasks: TaskGroup,
    command: StartHoldMusic | StopHoldMusic | StartStartupMusic | StopStartupMusic,
) -> None:
    match command:
        case StartHoldMusic():
            await _start_music(mouth.hold_music, shell.scopes, tasks)
        case StopHoldMusic():
            _stop_music(mouth.hold_music, shell.scopes, "hold music")
        case StartStartupMusic():
            await _start_music(mouth.startup_music, shell.startup_scopes, tasks)
        case StopStartupMusic():
            _stop_music(mouth.startup_music, shell.startup_scopes, "startup music")
        case _:
            assert_never(command)


async def _later(
    mouth: Mouth,
    emit: ObjectSendStream[Event],
    command: AwaitSilence | AwaitHold | AwaitAnswer | AwaitExpiry | Leave | VoiceNotification,
) -> None:
    match command:
        case AwaitSilence():
            await _await_silence(mouth, emit, command)
        case AwaitHold():
            await _await_hold(emit, command)
        case AwaitAnswer():
            await _await_answer(emit, command)
        case AwaitExpiry():
            await _await_expiry(emit, command)
        case VoiceNotification():
            await _voice_notification(mouth, emit, command)
        case Leave():
            await _leave(mouth, command)
        case _:
            assert_never(command)


def _voice(
    mouth: Mouth,
    emit: ObjectSendStream[Event],
    tasks: TaskGroup,
    shell: _Shell,
    command: Synthesize | CancelSynthesis | Play | Spoken | StopPlaying,
) -> None:
    match command:
        case Synthesize():
            _start_synthesis(mouth, emit, tasks, shell, command)
        case CancelSynthesis():
            _cancel_synthesis(shell, command)
        case Play(pcm=pcm, clip=True):
            mouth.clip_speaker.play(pcm)
        case Play(pcm=pcm):
            mouth.speaker.play(pcm)
        case Spoken(sentence=sentence, at=at):
            mouth.said_aloud(sentence, at)
        case StopPlaying(heard_at=heard_at):
            mouth.speaker.stop()
            logger.info(
                "interrupted, playback stopped %.0f ms after the voice was heard", (mouth.clock() - heard_at) * 1000
            )
        case _:
            assert_never(command)


def _cut_off(mouth: Mouth) -> None:
    mouth.speaker.stop()
    logger.info("cut off by a local program: everything the bridge played stopped")


def _refuse_tools(mouth: Mouth) -> None:
    mouth.refuse_tools()
    logger.info("cut off by a local program: tools refused until the next message")


async def _tell(mouth: Mouth, command: Tell) -> None:
    logger.info("telling the assistant of %s", command.news)
    await mouth.assistant.tell(told(command.news, mouth.news))


def _say_notification(mouth: Mouth, order: SayNotification) -> Interjected:
    logger.info("said the notification %r", order.sentence)
    return _interject(mouth, order.sentence, order.pcm)


def _clip(
    mouth: Mouth, shell: _Shell, command: Acknowledge | Announce | WarnVoiceLost | SayNotification | SayVoiceStarting
) -> Interjected | None:
    match command:
        case SayVoiceStarting():
            return _say_voice_starting(mouth)
        case Acknowledge():
            return _acknowledge(mouth, shell, command)
        case Announce():
            return _announce(mouth, command)
        case WarnVoiceLost():
            return _warn_voice_lost(mouth)
        case SayNotification():
            return _say_notification(mouth, command)
        case _:
            assert_never(command)


async def _local(mouth: Mouth, command: CutOff | RefuseTools | Tell | Dropped) -> None:
    match command:
        case Dropped(text=text):
            logger.info("dropped while the voice is not ready: %r", text)
        case CutOff():
            _cut_off(mouth)
        case RefuseTools():
            _refuse_tools(mouth)
        case Tell():
            await _tell(mouth, command)
        case _:
            assert_never(command)


def _latest(mouth: Mouth, rebuilds: MemoryObjectReceiveStream[Mouth]) -> Mouth:
    try:
        return _latest(rebuilds.receive_nowait(), rebuilds)
    except anyio.WouldBlock, anyio.EndOfStream:
        return mouth


def _take_rebuilt(mouth: Mouth, rebuilds: MemoryObjectReceiveStream[Mouth]) -> Mouth:
    rebuilt = _latest(mouth, rebuilds)
    if rebuilt is not mouth:
        logger.info("the rebuilt voice, clips and hold music are taken between turns")
    return rebuilt


async def _execute(
    mouth: Mouth, emit: ObjectSendStream[Event], tasks: TaskGroup, shell: _Shell, command: Command
) -> Interjected | Mouth | None:
    match command:
        case Synthesize() | CancelSynthesis() | Play() | Spoken() | StopPlaying():
            _voice(mouth, emit, tasks, shell, command)
        case AwaitSilence() | AwaitHold() | AwaitAnswer() | AwaitExpiry() | Leave() | VoiceNotification():
            _ = tasks.start_soon(_later, mouth, emit, command)
        case Acknowledge() | Announce() | WarnVoiceLost() | SayNotification() | SayVoiceStarting():
            return _clip(mouth, shell, command)
        case StartHoldMusic() | StopHoldMusic() | StartStartupMusic() | StopStartupMusic():
            await _music(mouth, shell, tasks, command)
        case Forward():
            await _forward(mouth, shell, command)
        case RunOrder():
            _ = tasks.start_soon(_run_order, mouth, emit, command)
        case CutOff() | RefuseTools() | Tell() | Dropped():
            await _local(mouth, command)
        case TakeRebuilt():
            return _take_rebuilt(mouth, shell.rebuilds)
        case _:
            assert_never(command)
    return None


def _report(mouth: Mouth, reports: tuple[Report, ...]) -> None:
    for report in reports:
        mouth.telemetry(report)


def _observe(mouth: Mouth, shell: _Shell, item: Event | Command) -> None:
    shell.trace, reports = observe(shell.trace, mouth.clock(), item)
    _report(mouth, reports)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ran:
    mouth: Mouth
    interjections: tuple[Event, ...]


async def _run(
    ran: _Ran,
    emit: ObjectSendStream[Event],
    tasks: TaskGroup,
    shell: _Shell,
    command: Command,
) -> _Ran:
    _observe(ran.mouth, shell, command)
    executed = await _execute(ran.mouth, emit, tasks, shell, command)
    match executed:
        case Interjected():
            return _Ran(mouth=ran.mouth, interjections=(*ran.interjections, executed))
        case Mouth():
            return _Ran(mouth=executed, interjections=ran.interjections)
        case None:
            return ran
        case _:
            assert_never(executed)


async def hold_conversation(
    mouth: Mouth,
    events: AsyncIterable[Event],
    emit: ObjectSendStream[Event],
    rebuilds: MemoryObjectReceiveStream[Mouth],
) -> None:
    state = new_conversation(
        voice_ready=mouth.voice_ready,
        settle=mouth.settle,
        hold_music_delay=mouth.hold_music_delay,
        unanswered=mouth.unanswered,
        unanswered_after=mouth.unanswered_after,
    )
    shell = _Shell(rebuilds)
    ran = _Ran(mouth=mouth, interjections=())
    try:
        async with anyio.create_task_group() as tasks:
            async for event in events:
                pending: list[Event] = [event]
                while pending:
                    taken = pending.pop(0)
                    _observe(ran.mouth, shell, taken)
                    state, commands = step(state, taken)
                    ran = _Ran(mouth=ran.mouth, interjections=())
                    for command in commands:
                        ran = await _run(ran, emit, tasks, shell, command)
                    pending.extend(ran.interjections)
            tasks.cancel_scope.cancel()
    finally:
        _report(ran.mouth, close(shell.trace))
