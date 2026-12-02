from collections import Counter
from dataclasses import fields, replace
from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from aican.features.conversation.domain.turn_taking import (
    ANNOUNCED_FROM,
    AgentsChanged,
    Announce,
    AnswerLasted,
    Asked,
    AssistantBusy,
    AssistantIdle,
    AwaitAnswer,
    AwaitHold,
    AwaitSilence,
    CancelSynthesis,
    Command,
    Conversation,
    CutAsked,
    Event,
    Forward,
    HoldLasted,
    Interjected,
    NotificationAsked,
    NotificationExpired,
    NotificationMissed,
    NotificationSaid,
    NotificationUnvoiced,
    NotificationVoiced,
    OrderFailed,
    Ordering,
    Play,
    PlaybackPaused,
    PlaybackResumed,
    Rebuilt,
    Reconfigured,
    RefuseTools,
    RunOrder,
    SayNotification,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    StartHoldMusic,
    StopHoldMusic,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    TakeRebuilt,
    Tell,
    Transcribed,
    Voiced,
    VoiceDetected,
    VoiceLoading,
    VoiceReady,
    new_conversation,
    step,
    unspoken,
)

TICKETS = st.integers(min_value=0, max_value=2)
MOMENTS = st.floats(min_value=0.0, max_value=100.0)
EVENTS: st.SearchStrategy[Event] = st.one_of(
    st.builds(Asked, sentences=st.lists(st.text(min_size=1), max_size=3).map(tuple), ending=st.booleans()),
    st.builds(AssistantBusy, at=MOMENTS),
    st.builds(AssistantIdle),
    st.builds(Voiced, ticket=TICKETS, pcm=st.just(b""), duration=st.floats(min_value=0.0, max_value=5.0), at=MOMENTS),
    st.builds(Synthesized, ticket=TICKETS, at=MOMENTS),
    st.builds(SynthesisFailed, ticket=TICKETS),
    st.builds(VoiceDetected, at=MOMENTS),
    st.builds(
        Transcribed,
        text=st.text(),
        at=MOMENTS,
        noise=st.booleans(),
        stops=st.booleans(),
        answered=st.booleans(),
        approving=st.booleans(),
        ordered=st.none() | st.sampled_from(Ordering),
    ),
    st.builds(SoundDismissed),
    st.builds(SpeechStarted, at=MOMENTS),
    st.builds(SpeechEnded, at=MOMENTS),
    st.builds(PlaybackPaused, at=MOMENTS),
    st.builds(PlaybackResumed, at=MOMENTS),
    st.builds(SilenceLasted, ticket=TICKETS, at=MOMENTS),
    st.builds(HoldLasted, ticket=TICKETS),
    st.builds(AnswerLasted, ticket=TICKETS),
    st.builds(AgentsChanged, at_work=st.integers(min_value=0, max_value=8)),
    st.builds(Interjected, duration=st.floats(min_value=0.0, max_value=5.0), at=MOMENTS),
    st.builds(CutAsked, at=MOMENTS),
    st.builds(
        NotificationAsked,
        sentence=st.text(min_size=1),
        kind=st.sampled_from(("timer", "task")),
        expires_after=st.floats(min_value=0.0, max_value=600.0),
    ),
    st.builds(NotificationVoiced, ticket=TICKETS, pcm=st.just(b"notice")),
    st.builds(NotificationUnvoiced, ticket=TICKETS),
    st.builds(NotificationExpired, ticket=TICKETS),
    st.builds(Reconfigured, settle=MOMENTS, hold_music_delay=MOMENTS, unanswered_after=MOMENTS),
    st.builds(Rebuilt),
    st.builds(OrderFailed, text=st.text(), reason=st.text(min_size=1), at=MOMENTS),
    st.builds(VoiceLoading),
    st.builds(VoiceReady, sentences=st.lists(st.text(min_size=1), max_size=2).map(tuple)),
)
RECONFIGURATIONS = st.builds(Reconfigured, settle=MOMENTS, hold_music_delay=MOMENTS, unanswered_after=MOMENTS)
START = new_conversation(
    voice_ready=True,
    unanswered=("Claude Code does not answer.",),
    settle=0.0,
    hold_music_delay=0.0,
    unanswered_after=0.0,
)
FLAGS = [field.name for field in fields(Conversation) if field.type is bool]


def commands_from(start: Conversation, events: list[Event]) -> tuple[Command, ...]:
    def advance(
        history: tuple[Conversation, tuple[Command, ...]], event: Event
    ) -> tuple[Conversation, tuple[Command, ...]]:
        state, commands = step(history[0], event)
        return state, (*history[1], *commands)

    return reduce(advance, events, (start, ()))[1]


def commands_of(events: list[Event]) -> tuple[Command, ...]:
    return commands_from(START, events)


def reused_tickets(commands: tuple[Command, ...]) -> list[int]:
    tickets = Counter(command.ticket for command in commands if isinstance(command, Synthesize))
    return [ticket for ticket, count in tickets.items() if count > 1]


def forwards(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, Forward | RunOrder))


def words(events: list[Event]) -> int:
    return sum(
        1 for event in events if (isinstance(event, Transcribed) and not event.noise) or isinstance(event, OrderFailed)
    )


@given(st.lists(EVENTS, max_size=50))
def test_words_are_never_forwarded_more_often_than_they_are_said(events: list[Event]) -> None:
    assert forwards(commands_of(events)) <= words(events)


@given(st.lists(EVENTS, max_size=50))
def test_a_synthesis_ticket_is_never_reused(events: list[Event]) -> None:
    assert reused_tickets(commands_of(events)) == []


def states_of(events: list[Event]) -> list[Conversation]:
    def advance(states: list[Conversation], event: Event) -> list[Conversation]:
        return [*states, step(states[-1], event)[0]]

    return reduce(advance, events, [START])


def wait_tickets(commands: tuple[Command, ...]) -> list[int]:
    return [command.ticket for command in commands if isinstance(command, AwaitSilence | AwaitHold | AwaitAnswer)]


def test_the_flags_of_the_conversation_are_its_boolean_fields() -> None:
    assert len(FLAGS) == 14


@given(st.lists(EVENTS, max_size=50))
def test_every_flag_of_the_conversation_stays_a_boolean(events: list[Event]) -> None:
    assert [
        (name, getattr(state, name))
        for state in states_of(events)
        for name in FLAGS
        if not isinstance(getattr(state, name), bool)
    ] == []


@given(st.lists(EVENTS, max_size=50))
def test_a_wait_ticket_is_never_reused(events: list[Event]) -> None:
    tickets = wait_tickets(commands_of(events))
    assert len(tickets) == len(set(tickets))


def announced(commands: tuple[Command, ...]) -> int:
    return sum(1 for command in commands if isinstance(command, Announce))


def changes(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, AgentsChanged))


@given(st.lists(EVENTS, max_size=50))
def test_agents_are_never_announced_more_often_than_they_change(events: list[Event]) -> None:
    assert announced(commands_of(events)) <= changes(events)


def announced_counts(commands: tuple[Command, ...]) -> list[int]:
    return [command.at_work for command in commands if isinstance(command, Announce)]


@given(st.lists(EVENTS, max_size=50))
def test_fewer_than_two_agents_at_work_are_never_announced(events: list[Event]) -> None:
    assert all(count >= ANNOUNCED_FROM for count in announced_counts(commands_of(events)))


def announced_while_heard(events: list[Event]) -> list[Announce]:
    def advance(history: tuple[Conversation, list[Announce]], event: Event) -> tuple[Conversation, list[Announce]]:
        state, commands = step(history[0], event)
        heard = state.hearing or state.utterances > 0
        return state, [*history[1], *(command for command in commands if heard and isinstance(command, Announce))]

    return reduce(advance, events, (START, list[Announce]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_no_announcement_is_made_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert announced_while_heard(events) == []


def replayed(event: Event, cancelled: frozenset[int], commands: tuple[Command, ...]) -> list[int]:
    if isinstance(event, Voiced) and event.ticket in cancelled and Play(pcm=event.pcm, clip=False) in commands:
        return [event.ticket]
    return []


def played_after_their_cancel(events: list[Event]) -> list[int]:
    def advance(
        history: tuple[Conversation, frozenset[int], list[int]], event: Event
    ) -> tuple[Conversation, frozenset[int], list[int]]:
        state, cancelled, played = history
        later, commands = step(state, event)
        abandoned = {command.ticket for command in commands if isinstance(command, CancelSynthesis)}
        return later, cancelled | abandoned, [*played, *replayed(event, cancelled, commands)]

    return reduce(advance, events, (START, frozenset[int](), list[int]()))[2]


@given(st.lists(EVENTS, max_size=50))
def test_a_cancelled_synthesis_is_never_played(events: list[Event]) -> None:
    assert played_after_their_cancel(events) == []


def ended_by(event: Event, ticket: int) -> bool:
    return isinstance(event, Synthesized | SynthesisFailed) and event.ticket == ticket


def orphaned(state: Conversation, event: Event) -> list[int]:
    before = state.synthesizing
    later, commands = step(state, event)
    if before is None or ended_by(event, before.ticket) or CancelSynthesis(ticket=before.ticket) in commands:
        return []
    kept = later.synthesizing is not None and later.synthesizing.ticket == before.ticket
    return [] if kept else [before.ticket]


def dropped_without_cancel(events: list[Event]) -> list[int]:
    def advance(history: tuple[Conversation, list[int]], event: Event) -> tuple[Conversation, list[int]]:
        state, orphans = history
        return step(state, event)[0], [*orphans, *orphaned(state, event)]

    return reduce(advance, events, (START, list[int]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_a_synthesis_dropped_before_its_voice_ended_is_cancelled(events: list[Event]) -> None:
    assert dropped_without_cancel(events) == []


def music_changes(commands: tuple[Command, ...]) -> str:
    return "".join(
        "+" if isinstance(command, StartHoldMusic) else "-"
        for command in commands
        if isinstance(command, StartHoldMusic | StopHoldMusic)
    )


@given(st.lists(EVENTS, max_size=50))
def test_the_hold_music_never_starts_twice_without_a_stop_between(events: list[Event]) -> None:
    assert "++" not in music_changes(commands_of(events))


def hold_music_starts_over_the_speaker(states: list[Conversation], events: list[Event]) -> list[Conversation]:
    return [
        before
        for before, event in zip(states, events, strict=False)
        if StartHoldMusic() in step(before, event)[1] and (before.hearing or before.utterances)
    ]


@given(st.lists(EVENTS, max_size=50))
def test_the_hold_music_never_starts_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert hold_music_starts_over_the_speaker(states_of(events), events) == []


def state_after(events: list[Event]) -> Conversation:
    return reduce(lambda state, event: step(state, event)[0], events, START)


@given(st.lists(EVENTS, max_size=50), MOMENTS)
def test_a_cut_leaves_nothing_to_say_nor_to_resume(events: list[Event], at: float) -> None:
    cut, _ = step(state_after(events), CutAsked(at=at))
    assert (unspoken(cut), cut.playing, cut.paused, cut.holding) == ((), (), None, False)


@given(st.lists(EVENTS, max_size=50), MOMENTS)
def test_a_cut_always_refuses_the_tools_and_tells_the_assistant(events: list[Event], at: float) -> None:
    _, commands = step(state_after(events), CutAsked(at=at))
    told = [command for command in commands if isinstance(command, Tell)]
    assert (RefuseTools() in commands, len(told)) == (True, 1)


def notified_while_heard(events: list[Event]) -> list[SayNotification]:
    def advance(
        history: tuple[Conversation, list[SayNotification]], event: Event
    ) -> tuple[Conversation, list[SayNotification]]:
        state, commands = step(history[0], event)
        heard = state.hearing or state.utterances > 0
        said = (command for command in commands if heard and isinstance(command, SayNotification))
        return state, [*history[1], *said]

    return reduce(advance, events, (START, list[SayNotification]()))[1]


@given(st.lists(EVENTS, max_size=50))
def test_no_notification_is_said_while_the_speaker_is_heard(events: list[Event]) -> None:
    assert notified_while_heard(events) == []


def asked(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, NotificationAsked))


def told_about_notifications(commands: tuple[Command, ...]) -> int:
    news = (command.news for command in commands if isinstance(command, Tell))
    return sum(1 for each in news if isinstance(each, NotificationSaid | NotificationMissed))


@given(st.lists(EVENTS, max_size=50))
def test_the_assistant_is_told_of_each_notification_at_most_once(events: list[Event]) -> None:
    assert told_about_notifications(commands_of(events)) <= asked(events)


def said_and_told(commands: tuple[Command, ...]) -> tuple[int, int]:
    said = sum(1 for command in commands if isinstance(command, SayNotification))
    news = (command.news for command in commands if isinstance(command, Tell))
    return said, sum(1 for each in news if isinstance(each, NotificationSaid))


@given(st.lists(EVENTS, max_size=50))
def test_every_notification_said_is_told_to_the_assistant(events: list[Event]) -> None:
    said, told = said_and_told(commands_of(events))
    assert said == told


def reconfigured_from(events: list[Event], reconfiguration: Reconfigured) -> Conversation:
    return step(states_of(events)[-1], reconfiguration)[0]


def with_settings_of(state: Conversation, reconfiguration: Reconfigured) -> Conversation:
    return replace(
        state,
        settle=reconfiguration.settle,
        hold_music_delay=reconfiguration.hold_music_delay,
        unanswered_after=reconfiguration.unanswered_after,
    )


@given(st.lists(EVENTS, max_size=50), RECONFIGURATIONS)
def test_a_reconfiguration_commands_nothing(events: list[Event], reconfiguration: Reconfigured) -> None:
    assert step(states_of(events)[-1], reconfiguration)[1] == ()


@given(st.lists(EVENTS, max_size=50), RECONFIGURATIONS)
def test_a_reconfiguration_changes_only_the_settings_it_carries(
    events: list[Event], reconfiguration: Reconfigured
) -> None:
    assert reconfigured_from(events, reconfiguration) == with_settings_of(states_of(events)[-1], reconfiguration)


def takes_while_busy(events: list[Event]) -> list[Conversation]:
    def busy_takes(state: Conversation, event: Event) -> bool:
        after, commands = step(state, event)
        busy = after.hearing or after.utterances > 0 or after.ending or after.holding or bool(unspoken(after))
        return busy and TakeRebuilt() in commands

    states = states_of(events)
    return [state for state, event in zip(states, events, strict=False) if busy_takes(state, event)]


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_is_never_taken_while_something_is_said_heard_or_held(events: list[Event]) -> None:
    assert takes_while_busy(events) == []


def takes(events: list[Event]) -> int:
    return sum(1 for command in commands_of(events) if isinstance(command, TakeRebuilt))


def rebuilds(events: list[Event]) -> int:
    return sum(1 for event in events if isinstance(event, Rebuilt))


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_is_never_taken_more_often_than_it_is_rebuilt(events: list[Event]) -> None:
    assert takes(events) <= rebuilds(events)


def left_waiting_while_quiet(events: list[Event]) -> list[Conversation]:
    return [
        state
        for state in states_of(events)
        if state.rebuilt
        and not (state.hearing or state.utterances > 0 or state.ending or state.holding or unspoken(state))
    ]


@given(st.lists(EVENTS, max_size=50))
def test_a_rebuilt_voice_never_waits_while_the_conversation_is_quiet(events: list[Event]) -> None:
    assert left_waiting_while_quiet(events) == []


UNREADY = replace(START, voice_ready=False)


def heard_and_taken(commands: tuple[Command, ...]) -> list[Command]:
    return [
        command
        for command in commands
        if isinstance(command, RunOrder) or (isinstance(command, Forward) and command.failure is None)
    ]


@given(st.lists(EVENTS.filter(lambda event: not isinstance(event, VoiceReady)), max_size=50))
def test_nothing_heard_is_taken_before_the_voice_is_ready(events: list[Event]) -> None:
    assert heard_and_taken(commands_from(UNREADY, events)) == []
