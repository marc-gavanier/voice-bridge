from dataclasses import dataclass, replace
from enum import Enum
from typing import Final, assert_never

ANNOUNCED_FROM: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Recording:
    name: str
    path: str


type Said = str | Recording


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    sentences: tuple[Said, ...]
    ending: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Voiced:
    ticket: int
    pcm: bytes
    duration: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesized:
    ticket: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SynthesisFailed:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceDetected:
    at: float


class Ordering(Enum):
    NAMED = "named"
    UNNAMED = "unnamed"


@dataclass(frozen=True, slots=True, kw_only=True)
class Transcribed:
    text: str
    at: float
    noise: bool
    stops: bool
    answered: bool
    approving: bool
    ordered: Ordering | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SoundDismissed:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechStarted:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SpeechEnded:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaybackPaused:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PlaybackResumed:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SilenceLasted:
    ticket: int
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerLasted:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantBusy:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantIdle:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentsChanged:
    at_work: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Interjected:
    duration: float
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class CutAsked:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationAsked:
    sentence: str
    kind: str
    expires_after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationVoiced:
    ticket: int
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationUnvoiced:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationExpired:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Reconfigured:
    settle: float
    hold_music_delay: float
    unanswered_after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Rebuilt:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderFailed:
    text: str
    reason: str
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceLoading:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceReady:
    sentences: tuple[Said, ...]


type Event = (
    Asked
    | Voiced
    | Synthesized
    | SynthesisFailed
    | VoiceDetected
    | Transcribed
    | SoundDismissed
    | SpeechStarted
    | SpeechEnded
    | PlaybackPaused
    | PlaybackResumed
    | SilenceLasted
    | HoldLasted
    | AnswerLasted
    | AssistantBusy
    | AssistantIdle
    | AgentsChanged
    | Interjected
    | CutAsked
    | NotificationAsked
    | NotificationVoiced
    | NotificationUnvoiced
    | NotificationExpired
    | Reconfigured
    | Rebuilt
    | OrderFailed
    | VoiceLoading
    | VoiceReady
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesize:
    ticket: int
    sentence: Said


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelSynthesis:
    ticket: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Play:
    pcm: bytes
    clip: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoken:
    sentence: str
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class StopPlaying:
    heard_at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Forward:
    text: str
    interrupted: bool
    acknowledging: bool
    pieces: int
    failure: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RunOrder:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Acknowledge:
    words: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitSilence:
    ticket: int
    until: float | None
    lasting: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitHold:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitAnswer:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class StartHoldMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StopHoldMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Leave:
    until: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Announce:
    at_work: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WarnVoiceLost:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class CutOff:
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class RefuseTools:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class BridgeCut:
    talking: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationSaid:
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NotificationMissed:
    kind: str


type News = BridgeCut | NotificationSaid | NotificationMissed


@dataclass(frozen=True, slots=True, kw_only=True)
class Tell:
    news: News


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceNotification:
    ticket: int
    sentence: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AwaitExpiry:
    ticket: int
    after: float


@dataclass(frozen=True, slots=True, kw_only=True)
class SayNotification:
    sentence: str
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeRebuilt:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Dropped:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SayVoiceStarting:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StartStartupMusic:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class StopStartupMusic:
    pass


type Command = (
    Synthesize
    | CancelSynthesis
    | Play
    | Spoken
    | StopPlaying
    | Forward
    | RunOrder
    | Acknowledge
    | AwaitSilence
    | AwaitHold
    | AwaitAnswer
    | StartHoldMusic
    | StopHoldMusic
    | Leave
    | Announce
    | WarnVoiceLost
    | CutOff
    | RefuseTools
    | Tell
    | VoiceNotification
    | AwaitExpiry
    | SayNotification
    | TakeRebuilt
    | Dropped
    | SayVoiceStarting
    | StartStartupMusic
    | StopStartupMusic
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Synthesis:
    ticket: int
    sentence: Said
    ends_at: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Scheduled:
    sentence: Said
    ends_at: float

    def plays_at(self, at: float) -> bool:
        return self.ends_at > at


@dataclass(frozen=True, slots=True, kw_only=True)
class Notification:
    ticket: int
    sentence: str
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class VoicedNotification:
    ticket: int
    sentence: str
    kind: str
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversation:
    waiting: tuple[Said, ...]
    synthesizing: Synthesis | None
    playing: tuple[Scheduled, ...]
    paused: tuple[Said, ...] | None
    interrupted: bool
    hearing: bool
    next_ticket: int
    heard: tuple[str, ...]
    answered: bool
    settling: int | None
    utterances: int
    reply_heard: bool
    voice_ended_at: float | None
    acknowledged: bool
    next_silence: int
    awaiting_hold: int | None
    holding: bool
    working: bool
    heard_from_claude_code: bool
    awaiting_answer: int | None
    ending: bool
    announcing: Announce | None
    voice_lost: bool
    settle: float
    hold_music_delay: float
    unanswered: tuple[Said, ...]
    unanswered_after: float
    interjected_until: float
    notifications: tuple[Notification | VoicedNotification, ...]
    next_notification: int
    rebuilt: bool
    ordering: bool
    held_since: float | None
    voice_ready: bool
    loading: bool


def new_conversation(
    *,
    voice_ready: bool,
    settle: float,
    hold_music_delay: float,
    unanswered: tuple[Said, ...],
    unanswered_after: float,
) -> Conversation:
    return Conversation(
        waiting=(),
        synthesizing=None,
        playing=(),
        paused=None,
        interrupted=False,
        hearing=False,
        next_ticket=0,
        heard=(),
        answered=False,
        settling=None,
        utterances=0,
        reply_heard=False,
        voice_ended_at=None,
        acknowledged=False,
        next_silence=0,
        awaiting_hold=None,
        holding=False,
        working=False,
        heard_from_claude_code=False,
        awaiting_answer=None,
        ending=False,
        announcing=None,
        voice_lost=False,
        settle=settle,
        hold_music_delay=hold_music_delay,
        unanswered=unanswered,
        unanswered_after=unanswered_after,
        interjected_until=0.0,
        notifications=(),
        next_notification=0,
        rebuilt=False,
        ordering=False,
        held_since=None,
        voice_ready=voice_ready,
        loading=False,
    )


type Step = tuple[Conversation, tuple[Command, ...]]


def unspoken(state: Conversation) -> tuple[Said, ...]:
    current = (state.synthesizing.sentence,) if state.synthesizing else ()
    return (*current, *state.waiting)


def _played_until(state: Conversation, at: float) -> float:
    return at if state.held_since is None else min(at, state.held_since)


def is_talking(state: Conversation, at: float) -> bool:
    return bool(unspoken(state)) or any(scheduled.plays_at(_played_until(state, at)) for scheduled in state.playing)


def _heard_until(state: Conversation, at: float) -> float:
    return max((at, state.interjected_until, *(scheduled.ends_at for scheduled in state.playing)))


def _sounds(state: Conversation, at: float) -> bool:
    streaming = state.synthesizing is not None and state.synthesizing.ends_at is not None
    return streaming or any(scheduled.plays_at(_played_until(state, at)) for scheduled in state.playing)


def _scheduled(state: Conversation) -> tuple[Scheduled, ...]:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ends_at is None:
        return state.playing
    return (*state.playing, Scheduled(sentence=synthesis.sentence, ends_at=synthesis.ends_at))


def _clip_sounds(state: Conversation, at: float) -> bool:
    until = _played_until(state, at)
    sounding = next((scheduled.sentence for scheduled in _scheduled(state) if scheduled.plays_at(until)), None)
    return isinstance(sounding, Recording)


def _cuts_reply(state: Conversation, at: float) -> bool:
    if _clip_sounds(state, at):
        return False
    return state.reply_heard and is_talking(state, at) and (_sounds(state, at) or not state.hearing)


def _stop_holding(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if not state.holding:
        return state, commands
    return replace(state, holding=False), (StopHoldMusic(), *commands)


def _await_hold(state: Conversation, commands: tuple[Command, ...], after: float) -> Step:
    if not state.working:
        return state, commands
    ticket = state.next_silence
    awaiting = replace(state, awaiting_hold=ticket, next_silence=ticket + 1)
    return awaiting, (*commands, AwaitHold(ticket=ticket, after=after + state.hold_music_delay))


def _await_hold_after_voice(state: Conversation, commands: tuple[Command, ...], at: float) -> Step:
    if unspoken(state):
        return state, commands
    return _await_hold(state, commands, after=_heard_until(state, at) - at)


def _hold(state: Conversation, ticket: int) -> Step:
    if state.awaiting_hold != ticket:
        return state, ()
    waited = replace(state, awaiting_hold=None)
    if state.holding or not state.voice_ready:
        return waited, ()
    if state.hearing or state.utterances:
        return _await_hold(waited, (), after=0.0)
    return replace(waited, holding=True), (StartHoldMusic(),)


def _await_answer(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.heard_from_claude_code or not state.unanswered:
        return state, commands
    ticket = state.next_silence
    awaiting = replace(state, awaiting_answer=ticket, next_silence=ticket + 1)
    return awaiting, (*commands, AwaitAnswer(ticket=ticket, after=state.unanswered_after))


def _unanswered(state: Conversation, ticket: int) -> Step:
    if state.awaiting_answer != ticket or state.heard_from_claude_code:
        return state, ()
    told = replace(state, working=False, awaiting_hold=None, waiting=(*state.waiting, *state.unanswered))
    return _synthesize_next(told, commands=())


def _is_quiet(state: Conversation) -> bool:
    return not (state.hearing or state.utterances or state.ending or unspoken(state))


def _announce_agents(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.announcing is None or not _is_quiet(state):
        return state, commands
    return replace(state, announcing=None), (*commands, state.announcing)


def _voiced(state: Conversation) -> tuple[VoicedNotification, ...]:
    return tuple(each for each in state.notifications if isinstance(each, VoicedNotification))


def _notify(state: Conversation, commands: tuple[Command, ...]) -> Step:
    ready = _voiced(state)
    if not ready or not _is_quiet(state):
        return state, commands
    left = tuple(each for each in state.notifications if not isinstance(each, VoicedNotification))
    notified = replace(state, notifications=left)
    said = tuple(
        command
        for each in ready
        for command in (
            SayNotification(sentence=each.sentence, pcm=each.pcm),
            Tell(news=NotificationSaid(kind=each.kind)),
        )
    )
    return notified, (*commands, *said)


def _announce(state: Conversation, commands: tuple[Command, ...]) -> Step:
    return _notify(*_announce_agents(state, commands))


def _synthesize_next(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.hearing or state.synthesizing is not None or not state.waiting:
        return _announce(state, commands)
    synthesis = Synthesis(ticket=state.next_ticket, sentence=state.waiting[0], ends_at=None)
    started = replace(state, waiting=state.waiting[1:], synthesizing=synthesis, next_ticket=synthesis.ticket + 1)
    return started, (*commands, Synthesize(ticket=synthesis.ticket, sentence=synthesis.sentence))


def _cancelled(state: Conversation) -> tuple[Command, ...]:
    if state.synthesizing is None:
        return ()
    return (CancelSynthesis(ticket=state.synthesizing.ticket),)


def _start_playing(state: Conversation, synthesis: Synthesis, event: Voiced) -> Step:
    if state.hearing:
        return replace(state, synthesizing=None, waiting=(synthesis.sentence, *state.waiting)), _cancelled(state)
    last_end = _heard_until(state, event.at)
    still_playing = tuple(each for each in state.playing if each.plays_at(_played_until(state, event.at)))
    started = replace(synthesis, ends_at=last_end + event.duration)
    playing = replace(state, synthesizing=started, playing=still_playing, reply_heard=True)
    spoken = (Spoken(sentence=synthesis.sentence, at=last_end),) if isinstance(synthesis.sentence, str) else ()
    return playing, (Play(pcm=event.pcm, clip=isinstance(synthesis.sentence, Recording)), *spoken)


def _play(state: Conversation, event: Voiced) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != event.ticket:
        return state, ()
    voiced = replace(state, voice_lost=False)
    if synthesis.ends_at is None:
        return _start_playing(voiced, synthesis, event)
    longer = replace(synthesis, ends_at=max(event.at, synthesis.ends_at) + event.duration)
    return replace(voiced, synthesizing=longer), (Play(pcm=event.pcm, clip=isinstance(synthesis.sentence, Recording)),)


def _played(state: Conversation, synthesis: Synthesis) -> tuple[Scheduled, ...]:
    if synthesis.ends_at is None:
        return state.playing
    return (*state.playing, Scheduled(sentence=synthesis.sentence, ends_at=synthesis.ends_at))


def _finish(state: Conversation, event: Synthesized) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != event.ticket:
        return state, ()
    if synthesis.ends_at is None:
        return _skip(state, event.ticket)
    voiced, commands = _synthesize_next(
        replace(state, synthesizing=None, playing=_played(state, synthesis)), commands=()
    )
    if unspoken(voiced):
        return voiced, commands
    if voiced.ending:
        return voiced, (*commands, Leave(until=synthesis.ends_at))
    return _await_hold(voiced, commands, after=synthesis.ends_at - event.at)


def _skip(state: Conversation, ticket: int) -> Step:
    synthesis = state.synthesizing
    if synthesis is None or synthesis.ticket != ticket:
        return state, ()
    skipped, commands = _synthesize_next(
        replace(state, synthesizing=None, playing=_played(state, synthesis)), commands=()
    )
    if unspoken(skipped):
        return skipped, commands
    if skipped.ending:
        until = max((scheduled.ends_at for scheduled in skipped.playing), default=0.0)
        return skipped, (*commands, Leave(until=until))
    return skipped, commands


def _fail(state: Conversation, ticket: int) -> Step:
    synthesis = state.synthesizing
    if state.voice_lost or synthesis is None or synthesis.ticket != ticket:
        return _skip(state, ticket)
    lost, commands = _skip(replace(state, voice_lost=True), ticket)
    return lost, (WarnVoiceLost(), *commands)


def _interrupt(state: Conversation, at: float) -> Step:
    if not _cuts_reply(state, at):
        return replace(state, hearing=True, awaiting_hold=None), ()
    unfinished = tuple(scheduled.sentence for scheduled in state.playing if scheduled.plays_at(at))
    stopped = (*unfinished, *unspoken(state))
    silenced = replace(
        state,
        waiting=(),
        synthesizing=None,
        playing=(),
        interrupted=True,
        hearing=True,
        awaiting_hold=None,
        interjected_until=at,
    )
    return replace(silenced, paused=(*(state.paused or ()), *stopped)), (
        *_cancelled(state),
        StopPlaying(heard_at=at),
    )


def _resume(state: Conversation) -> Step:
    heard = replace(state, hearing=False)
    if heard.paused is None:
        return _synthesize_next(heard, commands=())
    resumed = replace(heard, waiting=(*heard.paused, *heard.waiting), paused=None, interrupted=False)
    return _synthesize_next(resumed, commands=())


def _settle(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if state.utterances > 0:
        return state, commands
    ticket = state.next_silence
    return replace(state, settling=ticket, next_silence=ticket + 1), (
        *commands,
        AwaitSilence(
            ticket=ticket,
            until=None if state.voice_ended_at is None else state.voice_ended_at + state.settle,
            lasting=state.settle,
        ),
    )


def _transcribed(state: Conversation) -> Conversation:
    return replace(state, utterances=max(0, state.utterances - 1))


def _ordered(event: Transcribed) -> bool:
    return event.ordered is Ordering.NAMED or (event.ordered is Ordering.UNNAMED and not event.stops)


def _cuts(state: Conversation, event: Transcribed) -> bool:
    if _ordered(event):
        return False
    if event.stops:
        return is_talking(state, event.at)
    return not event.approving and _cuts_reply(state, event.at)


def _cut(state: Conversation, event: Transcribed) -> Step:
    if _cuts(state, event):
        silenced = replace(
            state, waiting=(), synthesizing=None, playing=(), interrupted=True, interjected_until=event.at
        )
        return silenced, (*_cancelled(state), StopPlaying(heard_at=event.at))
    if event.approving or _ordered(event) or _clip_sounds(state, event.at) or state.interjected_until <= event.at:
        return state, ()
    return replace(state, interjected_until=event.at), (StopPlaying(heard_at=event.at),)


def _hear(state: Conversation, event: Transcribed) -> Step:
    cut, commands = _cut(state, event)
    heard = replace(
        _transcribed(cut),
        heard=(*cut.heard, event.text),
        ordering=_ordered(event) and not cut.heard,
        answered=event.answered,
        paused=None,
        hearing=True,
        ending=False,
    )
    return _settle(heard, commands)


def _noise(state: Conversation) -> Step:
    if not state.heard:
        return _resume(_transcribed(state))
    return _settle(_transcribed(state), commands=())


def _dismiss(state: Conversation) -> Step:
    if not state.heard:
        return _announce(_transcribed(state), commands=())
    return _settle(_transcribed(state), commands=())


def _run_order(state: Conversation) -> Step:
    (text,) = state.heard
    ran = replace(state, heard=(), settling=None, interrupted=False, hearing=False, ordering=False)
    return _synthesize_next(ran, (RunOrder(text=text),))


def _order_failed(state: Conversation, event: OrderFailed) -> Step:
    forward = Forward(text=event.text, interrupted=False, acknowledging=False, pieces=1, failure=event.reason)
    told = _synthesize_next(replace(state, working=True), (forward,))
    return _await_answer(*_await_hold_after_voice(*told, event.at))


def _forward(state: Conversation, ticket: int, at: float) -> Step:
    if state.settling != ticket:
        return state, ()
    if state.ordering:
        return _run_order(state)
    acknowledging = not state.acknowledged and not is_talking(state, at)
    answered = acknowledging and state.answered and not state.interrupted and len(state.heard) == 1
    text = " ".join(state.heard)
    forward = Forward(
        text=text,
        interrupted=state.interrupted,
        acknowledging=acknowledging,
        pieces=len(state.heard),
        failure=None,
    )
    forwarded = replace(
        state,
        heard=(),
        settling=None,
        interrupted=False,
        hearing=False,
        reply_heard=False,
        acknowledged=state.acknowledged or acknowledging,
        working=state.working or not answered,
    )
    commands = (forward, Acknowledge(words=text)) if acknowledging else (forward,)
    return _await_answer(*_await_hold_after_voice(*_synthesize_next(forwarded, commands), at))


def _on_claude(state: Conversation, event: Asked | Voiced | Synthesized | SynthesisFailed) -> Step:
    match event:
        case Asked(sentences=sentences, ending=ending):
            return _synthesize_next(
                replace(
                    state,
                    waiting=(*state.waiting, *sentences),
                    acknowledged=False,
                    awaiting_hold=None,
                    ending=ending,
                ),
                commands=(),
            )
        case Voiced():
            return _play(state, event)
        case Synthesized():
            return _finish(state, event)
        case SynthesisFailed(ticket=ticket):
            return _fail(state, ticket)
        case _:
            assert_never(event)


def _on_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    match event:
        case VoiceDetected(at=at):
            return _interrupt(state, at)
        case Transcribed(noise=True):
            return _noise(state)
        case Transcribed():
            return _hear(state, event)
        case SoundDismissed():
            return _dismiss(state)
        case SpeechStarted():
            return replace(state, utterances=state.utterances + 1, settling=None), ()
        case SpeechEnded(at=at):
            return replace(state, voice_ended_at=at), ()
        case _:
            assert_never(event)


def _moved(end: float, since: float, by: float) -> float:
    return end + by if end > since else end


def _synthesis_moved(synthesis: Synthesis | None, since: float, by: float) -> Synthesis | None:
    if synthesis is None or synthesis.ends_at is None:
        return synthesis
    return replace(synthesis, ends_at=_moved(synthesis.ends_at, since, by))


def _resume_playback(state: Conversation, at: float) -> Step:
    since = state.held_since
    if since is None:
        return state, ()
    by = at - since
    resumed = replace(
        state,
        playing=tuple(replace(each, ends_at=_moved(each.ends_at, since, by)) for each in state.playing),
        synthesizing=_synthesis_moved(state.synthesizing, since, by),
        interjected_until=_moved(state.interjected_until, since, by),
        held_since=None,
    )
    if state.awaiting_hold is None:
        return resumed, ()
    return _await_hold(resumed, (), after=_heard_until(resumed, at) - at)


def _on_playback(state: Conversation, event: PlaybackPaused | PlaybackResumed) -> Step:
    match event:
        case PlaybackPaused(at=at):
            return replace(state, held_since=at if state.held_since is None else state.held_since), ()
        case PlaybackResumed(at=at):
            return _resume_playback(state, at)
        case _:
            assert_never(event)


def _on_wait(state: Conversation, event: SilenceLasted | HoldLasted | AnswerLasted | OrderFailed) -> Step:
    match event:
        case SilenceLasted(ticket=ticket, at=at):
            return _forward(state, ticket, at)
        case HoldLasted(ticket=ticket):
            return _hold(state, ticket)
        case AnswerLasted(ticket=ticket):
            return _unanswered(state, ticket)
        case OrderFailed():
            return _order_failed(state, event)
        case _:
            assert_never(event)


def _on_activity(state: Conversation, event: AssistantBusy | AssistantIdle) -> Step:
    match event:
        case AssistantBusy(at=at):
            busy = replace(state, working=True, heard_from_claude_code=True)
            return (busy, ()) if busy.hearing else _await_hold_after_voice(busy, (), at)
        case AssistantIdle():
            return _stop_holding(
                replace(state, working=False, awaiting_hold=None, heard_from_claude_code=True), commands=()
            )
        case _:
            assert_never(event)


def _on_agents(state: Conversation, event: AgentsChanged) -> Step:
    if event.at_work < ANNOUNCED_FROM:
        return replace(state, announcing=None), ()
    return _announce(replace(state, announcing=Announce(at_work=event.at_work)), commands=())


def _interject(state: Conversation, event: Interjected) -> Step:
    interjected = replace(state, interjected_until=_heard_until(state, event.at) + event.duration)
    if state.awaiting_hold is None:
        return interjected, ()
    return _await_hold(interjected, (), after=interjected.interjected_until - event.at)


def _reconfigure(state: Conversation, event: Reconfigured) -> Step:
    return replace(
        state,
        settle=event.settle,
        hold_music_delay=event.hold_music_delay,
        unanswered_after=event.unanswered_after,
    ), ()


def _on_bridge(
    state: Conversation,
    event: AgentsChanged
    | Interjected
    | Reconfigured
    | Rebuilt
    | PlaybackPaused
    | PlaybackResumed
    | VoiceLoading
    | VoiceReady,
) -> Step:
    match event:
        case AgentsChanged():
            return _on_agents(state, event)
        case Interjected():
            return _interject(state, event)
        case Reconfigured():
            return _reconfigure(state, event)
        case Rebuilt():
            return replace(state, rebuilt=True), ()
        case PlaybackPaused() | PlaybackResumed():
            return _on_playback(state, event)
        case VoiceLoading() | VoiceReady():
            return _on_readiness(state, event)
        case _:
            assert_never(event)


def _cut_off(state: Conversation, at: float) -> Step:
    silenced = replace(
        state,
        waiting=(),
        synthesizing=None,
        playing=(),
        paused=None,
        interrupted=False,
        awaiting_hold=None,
        interjected_until=at,
        ending=False,
    )
    told = Tell(news=BridgeCut(talking=is_talking(state, at)))
    return _stop_holding(silenced, (*_cancelled(state), CutOff(at=at), RefuseTools(), told))


def _ask(state: Conversation, event: NotificationAsked) -> Step:
    ticket = state.next_notification
    asked = Notification(ticket=ticket, sentence=event.sentence, kind=event.kind)
    return replace(state, notifications=(*state.notifications, asked), next_notification=ticket + 1), (
        VoiceNotification(ticket=ticket, sentence=event.sentence),
        AwaitExpiry(ticket=ticket, after=event.expires_after),
    )


def _with_voice(
    each: Notification | VoicedNotification, event: NotificationVoiced
) -> Notification | VoicedNotification:
    if each.ticket != event.ticket:
        return each
    return VoicedNotification(ticket=each.ticket, sentence=each.sentence, kind=each.kind, pcm=event.pcm)


def _ready(state: Conversation, event: NotificationVoiced) -> Step:
    voiced = tuple(_with_voice(each, event) for each in state.notifications)
    return _notify(replace(state, notifications=voiced), commands=())


def _miss(state: Conversation, ticket: int) -> Step:
    missed = tuple(each for each in state.notifications if each.ticket == ticket)
    if not missed:
        return state, ()
    left = tuple(each for each in state.notifications if each.ticket != ticket)
    return replace(state, notifications=left), (Tell(news=NotificationMissed(kind=missed[0].kind)),)


def _on_program(
    state: Conversation,
    event: CutAsked | NotificationAsked | NotificationVoiced | NotificationUnvoiced | NotificationExpired,
) -> Step:
    match event:
        case CutAsked(at=at):
            return _cut_off(state, at)
        case NotificationAsked():
            return _ask(state, event)
        case NotificationVoiced():
            return _ready(state, event)
        case NotificationUnvoiced(ticket=ticket) | NotificationExpired(ticket=ticket):
            return _miss(state, ticket)
        case _:
            assert_never(event)


def _unready_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    match event:
        case Transcribed(noise=False, text=text):
            return state, (Dropped(text=text),)
        case _:
            return state, ()


def _loading(state: Conversation) -> Step:
    if state.voice_ready or state.loading:
        return state, ()
    return replace(state, loading=True), (SayVoiceStarting(), StartStartupMusic())


def _voice_ready(state: Conversation, event: VoiceReady) -> Step:
    if state.voice_ready:
        return state, ()
    ready = replace(state, voice_ready=True, loading=False)
    if not state.loading:
        return ready, ()
    return _synthesize_next(replace(ready, waiting=(*event.sentences, *ready.waiting)), (StopStartupMusic(),))


def _on_readiness(state: Conversation, event: VoiceLoading | VoiceReady) -> Step:
    match event:
        case VoiceLoading():
            return _loading(state)
        case VoiceReady():
            return _voice_ready(state, event)
        case _:
            assert_never(event)


def _from_speaker(
    state: Conversation, event: VoiceDetected | Transcribed | SoundDismissed | SpeechStarted | SpeechEnded
) -> Step:
    if not state.voice_ready:
        return _unready_speaker(state, event)
    return _on_speaker(state, event)


def _step(state: Conversation, event: Event) -> Step:
    match event:
        case Asked() | Voiced() | Synthesized() | SynthesisFailed():
            return _on_claude(state, event)
        case VoiceDetected() | Transcribed() | SoundDismissed() | SpeechStarted() | SpeechEnded():
            return _from_speaker(state, event)
        case SilenceLasted() | HoldLasted() | AnswerLasted() | OrderFailed():
            return _on_wait(state, event)
        case AssistantBusy() | AssistantIdle():
            return _on_activity(state, event)
        case (
            AgentsChanged()
            | Interjected()
            | Reconfigured()
            | Rebuilt()
            | PlaybackPaused()
            | PlaybackResumed()
            | VoiceLoading()
            | VoiceReady()
        ):
            return _on_bridge(state, event)
        case CutAsked() | NotificationAsked() | NotificationVoiced() | NotificationUnvoiced() | NotificationExpired():
            return _on_program(state, event)
        case _:
            assert_never(event)


def _take_rebuilt(state: Conversation, commands: tuple[Command, ...]) -> Step:
    if not state.rebuilt or state.holding or not _is_quiet(state):
        return state, commands
    return replace(state, rebuilt=False), (*commands, TakeRebuilt())


def step(state: Conversation, event: Event) -> Step:
    return _take_rebuilt(*_step(state, event))
