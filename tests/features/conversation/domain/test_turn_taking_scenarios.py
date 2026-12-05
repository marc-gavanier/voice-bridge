from dataclasses import dataclass, replace
from functools import reduce

from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.conversation.domain.turn_taking import (
    Acknowledge,
    AgentsChanged,
    Announce,
    AnswerLasted,
    Asked,
    AssistantBusy,
    AssistantIdle,
    AwaitAnswer,
    AwaitExpiry,
    AwaitHold,
    AwaitSilence,
    BridgeCut,
    CancelSynthesis,
    Command,
    Conversation,
    CutAsked,
    CutOff,
    Dropped,
    Event,
    Forward,
    HoldLasted,
    Interjected,
    Leave,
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
    Recording,
    RefuseTools,
    RunOrder,
    Said,
    SayNotification,
    SayVoiceStarting,
    SilenceLasted,
    SoundDismissed,
    SpeechStarted,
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
    Transcribed,
    Voiced,
    VoiceDetected,
    VoiceLoading,
    VoiceNotification,
    VoiceReady,
    WarnVoiceLost,
    new_conversation,
    step,
    unspoken,
)


def order(text: str, *, stops: bool, ordering: Ordering = Ordering.NAMED) -> Transcribed:
    return Transcribed(
        text=text, at=SILENT_AT, noise=False, stops=stops, answered=False, approving=False, ordered=ordering
    )


def plain_words(text: str, *, at: float) -> Transcribed:
    return Transcribed(ordered=None, text=text, at=at, noise=False, stops=False, answered=False, approving=False)


scenarios("turn_taking.feature")

SPEAKING_AT = 1.0
SILENT_AT = 5.0
NO_SILENCE = -1
RECORDED = b"recorded"
UNANSWERED = "The assistant waits for a confirmation on its screen."
FIRST_TICKET = 0
OVER_THE_ACKNOWLEDGEMENT = SILENT_AT + 1.0
CUT_AT = 2.0
NOTICE = b"notice"
EXPIRY = 60.0
READY_TO_START = "Ready to start."


@dataclass(frozen=True)
class Turn:
    state: Conversation
    commands: tuple[Command, ...] = ()
    silences: tuple[int, ...] = ()
    holds: tuple[int, ...] = ()
    answers: tuple[int, ...] = ()
    notifications: tuple[tuple[str, int], ...] = ()


def kinds(commands: tuple[Command, ...]) -> tuple[type[Command], ...]:
    return tuple(type(command) for command in commands)


def acknowledgements(commands: tuple[Command, ...]) -> tuple[Acknowledge, ...]:
    return tuple(command for command in commands if isinstance(command, Acknowledge))


def after(turn: Turn, event: Event) -> Turn:
    state, commands = step(turn.state, event)
    awaited = tuple(command.ticket for command in commands if isinstance(command, AwaitSilence))
    holds = tuple(command.ticket for command in commands if isinstance(command, AwaitHold))
    answers = tuple(command.ticket for command in commands if isinstance(command, AwaitAnswer))
    notifications = tuple(
        (command.sentence, command.ticket) for command in commands if isinstance(command, VoiceNotification)
    )
    return Turn(
        state=state,
        commands=commands,
        silences=(*turn.silences, *awaited),
        holds=(*turn.holds, *holds),
        answers=(*turn.answers, *answers),
        notifications=(*turn.notifications, *notifications),
    )


def after_all(turn: Turn, *events: Event) -> Turn:
    def combined(before: Turn, event: Event) -> Turn:
        later = after(before, event)
        return replace(later, commands=(*before.commands, *later.commands))

    return reduce(combined, events, replace(turn, commands=()))


def whole_voice(turn: Turn, *, ticket: int, pcm: bytes, duration: float, at: float) -> Turn:
    return after_all(turn, Voiced(ticket=ticket, pcm=pcm, duration=duration, at=at), Synthesized(ticket=ticket, at=at))


def latest_silence(turn: Turn) -> int:
    return (NO_SILENCE, *turn.silences)[-1]


def synthesizing_ticket(turn: Turn) -> int:
    assert turn.state.synthesizing is not None
    return turn.state.synthesizing.ticket


def recording(name: str) -> Recording:
    return Recording(name=name, path=f"/clips/{name}")


@given("the assistant is silent", target_fixture="turn")
def claude_is_silent() -> Turn:
    return Turn(
        state=new_conversation(voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0)
    )


@given("the assistant has not answered since the bridge started", target_fixture="turn")
def claude_code_has_not_answered() -> Turn:
    return Turn(
        state=new_conversation(
            voice_ready=True, unanswered=(UNANSWERED,), unanswered_after=10.0, settle=0.0, hold_music_delay=0.0
        )
    )


def unanswered_words(state: Conversation) -> Turn:
    said = after(
        Turn(state=state),
        plain_words("Where are we?", at=SILENT_AT),
    )
    return after(said, SilenceLasted(ticket=latest_silence(said), at=SILENT_AT))


@given("the speaker's words reached an assistant that never answered", target_fixture="turn")
def words_reached_a_claude_code_that_never_answered() -> Turn:
    return unanswered_words(
        new_conversation(
            voice_ready=True, unanswered=(UNANSWERED,), unanswered_after=10.0, settle=0.0, hold_music_delay=0.0
        )
    )


@given(
    "the speaker's words reached an assistant that never answered, with a long wait for the music",
    target_fixture="turn",
)
def words_reached_a_claude_code_that_never_answered_with_a_long_wait() -> Turn:
    return unanswered_words(
        new_conversation(
            voice_ready=True, unanswered=(UNANSWERED,), unanswered_after=10.0, hold_music_delay=60.0, settle=0.0
        )
    )


@given("the assistant told the bridge it works", target_fixture="turn")
def claude_code_told_the_bridge_it_works(turn: Turn) -> Turn:
    return after(turn, AssistantBusy(at=SILENT_AT))


@given("the wait for an answer went on", target_fixture="turn")
def the_wait_for_an_answer_went_on(turn: Turn) -> Turn:
    return after(turn, AnswerLasted(ticket=turn.answers[-1]))


@when("the wait for an answer goes on", target_fixture="turn")
def the_wait_for_an_answer_goes_on(turn: Turn) -> Turn:
    return after(turn, AnswerLasted(ticket=turn.answers[-1]))


@when("the wait for the earlier words goes on", target_fixture="turn")
def the_wait_for_the_earlier_words_goes_on(turn: Turn) -> Turn:
    return after(turn, AnswerLasted(ticket=turn.answers[0]))


@given(parsers.parse('the assistant is replying "{first}" then "{second}"'), target_fixture="turn")
def claude_is_replying(first: str, second: str) -> Turn:
    asked = after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        Asked(sentences=(first, second), ending=False),
    )
    return whole_voice(asked, ticket=synthesizing_ticket(asked), pcm=b"", duration=3.0, at=0.0)


@given("the speaker cut the assistant off", target_fixture="turn")
def the_speaker_cut_claude_off(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=SPEAKING_AT))


@given("the speaker is talking", target_fixture="turn")
def the_speaker_is_talking() -> Turn:
    return after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        VoiceDetected(at=SPEAKING_AT),
    )


@given("the speaker started talking", target_fixture="turn")
def the_speaker_started_talking(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=SPEAKING_AT))


@given(parsers.parse('the assistant\'s voice for "{sentence}" was ready'), target_fixture="turn")
def claudes_voice_was_ready(turn: Turn, sentence: str) -> Turn:
    return claudes_voice_is_ready(turn, sentence)


@given(parsers.re(r'the assistant replied "(?P<sentence>[^"]*)"$'), target_fixture="turn")
def claude_replied(turn: Turn, sentence: str) -> Turn:
    return after(turn, Asked(sentences=(sentence,), ending=False))


def voiced(turn: Turn, sentence: str, duration: float) -> Turn:
    asked = after(turn, Asked(sentences=(sentence,), ending=False))
    ticket = next(command.ticket for command in asked.commands if isinstance(command, Synthesize))
    return whole_voice(asked, ticket=ticket, pcm=b"", duration=duration, at=SPEAKING_AT)


@given(parsers.parse('the assistant said "{sentence}"'), target_fixture="turn")
def claude_said(turn: Turn, sentence: str) -> Turn:
    return voiced(turn, sentence, duration=SILENT_AT - SPEAKING_AT - 1.0)


@given(parsers.parse('the assistant is saying "{sentence}"'), target_fixture="turn")
def claude_is_saying(turn: Turn, sentence: str) -> Turn:
    return voiced(turn, sentence, duration=SILENT_AT - SPEAKING_AT + 1.0)


def working_on(words: str) -> Turn:
    said = after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        plain_words(words, at=SILENT_AT),
    )
    return after(said, SilenceLasted(ticket=latest_silence(said), at=SILENT_AT))


@given(parsers.parse('the assistant is working on "{words}"'), target_fixture="turn")
def claude_is_working_on(words: str) -> Turn:
    return working_on(words)


@given(parsers.parse('the assistant replied "{first}" then "{second}"'), target_fixture="turn")
def claude_replied_two_sentences(turn: Turn, first: str, second: str) -> Turn:
    return after(turn, Asked(sentences=(first, second), ending=False))


@given("the assistant is done", target_fixture="turn")
def claude_was_done(turn: Turn) -> Turn:
    return after(turn, AssistantIdle())


@when("the assistant is done", target_fixture="turn")
def claude_is_done(turn: Turn) -> Turn:
    return after(turn, AssistantIdle())


@given("the assistant started working on its own", target_fixture="turn")
def claude_started_working_on_its_own() -> Turn:
    return after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        AssistantBusy(at=SILENT_AT),
    )


@when("the assistant starts working on its own", target_fixture="turn")
def claude_starts_working_on_its_own(turn: Turn) -> Turn:
    return after(turn, AssistantBusy(at=SILENT_AT))


@given(parsers.parse('the assistant said goodbye with "{sentence}"'), target_fixture="turn")
def claude_said_goodbye(turn: Turn, sentence: str) -> Turn:
    return after(turn, Asked(sentences=(sentence,), ending=True))


@given(parsers.parse('the assistant is saying goodbye with "{sentence}"'), target_fixture="turn")
def claude_is_saying_goodbye(turn: Turn, sentence: str) -> Turn:
    asked = after(turn, Asked(sentences=(sentence,), ending=True))
    return whole_voice(asked, ticket=synthesizing_ticket(asked), pcm=b"", duration=3.0, at=0.0)


@given("the speaker only made a noise", target_fixture="turn")
def the_speaker_made_a_noise(turn: Turn) -> Turn:
    return after(
        turn,
        Transcribed(ordered=None, text="", at=SILENT_AT, noise=True, stops=False, answered=False, approving=False),
    )


@given("the speaker made a sound too short to be heard", target_fixture="turn")
def the_speaker_made_a_short_sound(turn: Turn) -> Turn:
    return after(turn, SoundDismissed())


@when("the speaker makes a sound too short to be heard", target_fixture="turn")
def the_speaker_makes_a_short_sound(turn: Turn) -> Turn:
    return after(turn, SoundDismissed())


@given("the hold music plays", target_fixture="turn")
def the_hold_music_plays() -> Turn:
    working = working_on("Where are we?")
    return after(working, HoldLasted(ticket=working.holds[-1]))


@given(parsers.re(r"an agent started and (?P<count>\d+) (?:is|are) at work"), target_fixture="turn")
def an_agent_started(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@when(parsers.re(r"an agent starts and (?P<count>\d+) (?:is|are) at work"), target_fixture="turn")
def an_agent_starts(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@given(parsers.re(r"an agent finished and (?P<count>\d+) (?:is|are) left at work"), target_fixture="turn")
def an_agent_finished(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@when(parsers.re(r"an agent finishes and (?P<count>\d+) (?:is|are) left at work"), target_fixture="turn")
def an_agent_finishes(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@given(parsers.re(r"an agent was resumed and (?P<count>\d+) (?:is|are) at work"), target_fixture="turn")
def an_agent_was_resumed(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@when(parsers.re(r"an agent is resumed and (?P<count>\d+) (?:is|are) at work"), target_fixture="turn")
def an_agent_is_resumed(turn: Turn, count: str) -> Turn:
    return after(turn, AgentsChanged(at_work=int(count)))


@given("the speaker cut in", target_fixture="turn")
def the_speaker_cut_in(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=SILENT_AT))


@when("the wait goes on", target_fixture="turn")
def the_wait_goes_on(turn: Turn) -> Turn:
    return after(turn, HoldLasted(ticket=turn.holds[-1]))


@when(parsers.parse('the assistant\'s voice for "{sentence}" is ready'), target_fixture="turn")
def claudes_voice_is_ready(turn: Turn, sentence: str) -> Turn:
    assert turn.state.synthesizing is not None
    assert turn.state.synthesizing.sentence == sentence
    return whole_voice(turn, ticket=synthesizing_ticket(turn), pcm=b"voice", duration=1.0, at=SILENT_AT)


def first_piece(turn: Turn, sentence: Said) -> Turn:
    assert turn.state.synthesizing is not None
    assert turn.state.synthesizing.sentence == sentence
    return after(turn, Voiced(ticket=synthesizing_ticket(turn), pcm=b"voice", duration=3.0, at=0.0))


@when(parsers.parse('the first piece of the assistant\'s voice for "{sentence}" is ready'), target_fixture="turn")
def the_first_piece_is_ready(turn: Turn, sentence: str) -> Turn:
    return first_piece(turn, sentence)


@given(parsers.parse('the first piece of the assistant\'s voice for "{sentence}" was ready'), target_fixture="turn")
def the_first_piece_was_ready(turn: Turn, sentence: str) -> Turn:
    return first_piece(turn, sentence)


@when(parsers.parse('the rest of the assistant\'s voice for "{sentence}" arrives'), target_fixture="turn")
def the_rest_of_the_voice_arrives(turn: Turn, sentence: Said) -> Turn:
    assert turn.state.synthesizing is not None
    assert turn.state.synthesizing.sentence == sentence
    return whole_voice(turn, ticket=synthesizing_ticket(turn), pcm=b"voice", duration=1.0, at=SPEAKING_AT)


@when(parsers.parse('the assistant\'s voice for "{sentence}" fails'), target_fixture="turn")
def claudes_voice_fails(turn: Turn, sentence: str) -> Turn:
    assert turn.state.synthesizing is not None
    assert turn.state.synthesizing.sentence == sentence
    return after(turn, SynthesisFailed(ticket=synthesizing_ticket(turn)))


@given(parsers.parse('the assistant\'s voice for "{sentence}" failed'), target_fixture="turn")
def claudes_voice_failed(turn: Turn, sentence: str) -> Turn:
    return claudes_voice_fails(turn, sentence)


@when("the voice of an older sentence fails", target_fixture="turn")
def the_voice_of_an_older_sentence_fails(turn: Turn) -> Turn:
    return after(turn, SynthesisFailed(ticket=FIRST_TICKET))


@then("the bridge warns that the voice is lost")
def the_bridge_warns_that_the_voice_is_lost(turn: Turn) -> None:
    assert WarnVoiceLost() in turn.commands


@then("the bridge does not warn that the voice is lost")
def the_bridge_does_not_warn_that_the_voice_is_lost(turn: Turn) -> None:
    assert WarnVoiceLost() not in turn.commands


@then(parsers.parse('the warning comes before the assistant starts saying "{sentence}"'))
def the_warning_comes_before(turn: Turn, sentence: str) -> None:
    assert turn.commands == (WarnVoiceLost(), Synthesize(ticket=synthesizing_ticket(turn), sentence=sentence))


@given(parsers.parse('the speaker said "{words}"'), target_fixture="turn")
def the_speaker_said(turn: Turn, words: str) -> Turn:
    return after(turn, plain_words(words, at=SILENT_AT))


@given(parsers.parse('the speaker said "{words}", which its acknowledgement answers'), target_fixture="turn")
def the_speaker_said_words_the_acknowledgement_answers(turn: Turn, words: str) -> Turn:
    return after(
        turn,
        Transcribed(ordered=None, text=words, at=SILENT_AT, answered=True, noise=False, stops=False, approving=False),
    )


@given(parsers.parse('the speaker asked to stop with "{words}"'), target_fixture="turn")
def the_speaker_asked_to_stop(turn: Turn, words: str) -> Turn:
    return the_speaker_asks_to_stop(turn, words)


@when(parsers.parse('the speaker asks to stop with "{words}"'), target_fixture="turn")
def the_speaker_asks_to_stop(turn: Turn, words: str) -> Turn:
    return after(
        turn,
        Transcribed(ordered=None, text=words, at=SILENT_AT, stops=True, noise=False, answered=False, approving=False),
    )


@given(parsers.parse('the speaker gave the order "{words}"'), target_fixture="turn")
def the_speaker_gave_the_order(turn: Turn, words: str) -> Turn:
    return after(turn, order(words, stops=False))


@when(parsers.parse('the speaker gives the order "{words}", which sounds like a stop'), target_fixture="turn")
def the_speaker_gives_an_order_that_sounds_like_a_stop(turn: Turn, words: str) -> Turn:
    return after(turn, order(words, stops=True))


@given(parsers.parse('the speaker gave the order "{words}" without a name'), target_fixture="turn")
def the_speaker_gave_an_unnamed_order(turn: Turn, words: str) -> Turn:
    return after(turn, order(words, stops=False, ordering=Ordering.UNNAMED))


@when(parsers.parse('the speaker gives the order "{words}" without a name'), target_fixture="turn")
def the_speaker_gives_an_unnamed_order(turn: Turn, words: str) -> Turn:
    return the_speaker_gave_an_unnamed_order(turn, words)


@given(
    parsers.parse('the speaker gave the order "{words}" without a name, which sounds like a stop'),
    target_fixture="turn",
)
def the_speaker_gave_an_unnamed_order_that_sounds_like_a_stop(turn: Turn, words: str) -> Turn:
    return after(turn, order(words, stops=True, ordering=Ordering.UNNAMED))


@when(
    parsers.parse('the speaker gives the order "{words}" without a name, which sounds like a stop'),
    target_fixture="turn",
)
def the_speaker_gives_an_unnamed_order_that_sounds_like_a_stop(turn: Turn, words: str) -> Turn:
    return the_speaker_gave_an_unnamed_order_that_sounds_like_a_stop(turn, words)


@when(parsers.parse('the order "{words}" fails because "{reason}"'), target_fixture="turn")
def the_order_fails(turn: Turn, words: str, reason: str) -> Turn:
    return after(turn, OrderFailed(text=words, reason=reason, at=SILENT_AT))


@then(parsers.parse('the bridge runs the order "{words}"'))
def the_bridge_runs_the_order(turn: Turn, words: str) -> None:
    assert RunOrder(text=words) in turn.commands


@then(parsers.parse('the assistant hears "{words}" with the failure "{reason}"'))
def claude_hears_with_the_failure(turn: Turn, words: str, reason: str) -> None:
    assert (forwarded(turn).text, forwarded(turn).failure) == (words, reason)


@given("the speaker stayed silent", target_fixture="turn")
def the_speaker_stayed_silent(turn: Turn) -> Turn:
    return after(turn, SilenceLasted(ticket=latest_silence(turn), at=SILENT_AT))


@given("the speaker began some words", target_fixture="turn")
def the_speaker_began_some_words(turn: Turn) -> Turn:
    return after(turn, SpeechStarted(at=SPEAKING_AT))


@given("the speaker went on", target_fixture="turn")
def the_speaker_went_on(turn: Turn) -> Turn:
    return after(turn, SpeechStarted(at=SPEAKING_AT))


@when(parsers.parse('the assistant replies "{sentence}"'), target_fixture="turn")
def claude_replies(turn: Turn, sentence: str) -> Turn:
    return after(turn, Asked(sentences=(sentence,), ending=False))


@when("the speaker keeps talking", target_fixture="turn")
def the_speaker_keeps_talking(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=SPEAKING_AT + 0.02))


@when(parsers.parse("the speaker starts talking at {at:g} s"), target_fixture="turn")
def the_speaker_starts_talking_at(turn: Turn, at: float) -> Turn:
    return after(turn, VoiceDetected(at=at))


@when("the speaker starts talking", target_fixture="turn")
def the_speaker_starts_talking(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=SPEAKING_AT))


@when("the speaker only makes a noise", target_fixture="turn")
def the_speaker_makes_a_noise(turn: Turn) -> Turn:
    return after(
        turn,
        Transcribed(ordered=None, text="", at=SILENT_AT, noise=True, stops=False, answered=False, approving=False),
    )


@when(parsers.parse('the speaker says "{words}"'), target_fixture="turn")
def the_speaker_says(turn: Turn, words: str) -> Turn:
    return after(turn, plain_words(words, at=SILENT_AT))


@when("the speaker stays silent", target_fixture="turn")
def the_speaker_stays_silent(turn: Turn) -> Turn:
    return after(turn, SilenceLasted(ticket=latest_silence(turn), at=SILENT_AT))


@when("the silence after the first words ends", target_fixture="turn")
def the_silence_after_the_first_words_ends(turn: Turn) -> Turn:
    return after(turn, SilenceLasted(ticket=turn.silences[0], at=SILENT_AT))


@then("the assistant's voice stops")
def claudes_voice_stops(turn: Turn) -> None:
    assert StopPlaying(heard_at=SPEAKING_AT) in turn.commands


@then("the assistant's voice plays")
def claudes_voice_plays(turn: Turn) -> None:
    assert Play(pcm=b"voice", clip=False) in turn.commands


@then("the assistant's voice does not play")
def claudes_voice_does_not_play(turn: Turn) -> None:
    assert not any(isinstance(command, Play) for command in turn.commands)


@then("the synthesis under way is abandoned")
def the_synthesis_under_way_is_abandoned(turn: Turn) -> None:
    assert any(isinstance(command, CancelSynthesis) for command in turn.commands)


@then("no synthesis is abandoned")
def no_synthesis_is_abandoned(turn: Turn) -> None:
    assert not any(isinstance(command, CancelSynthesis) for command in turn.commands)


@then("the assistant's voice stops when the stop is understood")
def claudes_voice_stops_when_the_stop_is_understood(turn: Turn) -> None:
    assert StopPlaying(heard_at=SILENT_AT) in turn.commands


@then("the assistant's voice is not stopped")
def claudes_voice_is_not_stopped(turn: Turn) -> None:
    assert not any(isinstance(command, StopPlaying) for command in turn.commands)


@then(parsers.parse('the bridge tells it says "{sentence}" from {at:f} s'))
def the_bridge_tells_it_says(turn: Turn, sentence: str, at: float) -> None:
    assert Spoken(sentence=sentence, at=at) in turn.commands


@then("the bridge tells nothing it says")
def the_bridge_tells_nothing_it_says(turn: Turn) -> None:
    assert not any(isinstance(command, Spoken) for command in turn.commands)


@then("nothing happens")
def nothing_happens(turn: Turn) -> None:
    assert turn.commands == ()


@then(parsers.parse('the assistant still has to say "{first}" then "{second}"'))
def claude_still_has_to_say(turn: Turn, first: str, second: str) -> None:
    assert unspoken(turn.state) == (first, second)


@then("the assistant has nothing left to say")
def claude_has_nothing_left_to_say(turn: Turn) -> None:
    assert unspoken(turn.state) == ()


def forwarded(turn: Turn) -> Forward:
    return next(command for command in turn.commands if isinstance(command, Forward))


@then(parsers.parse('the assistant hears "{words}" as an interruption'))
def claude_hears_an_interruption(turn: Turn, words: str) -> None:
    assert (forwarded(turn).text, forwarded(turn).interrupted) == (words, True)


@then(parsers.parse('the assistant hears "{words}"'))
def claude_hears(turn: Turn, words: str) -> None:
    assert (forwarded(turn).text, forwarded(turn).interrupted) == (words, False)


@then("the assistant hears nothing yet")
def claude_hears_nothing_yet(turn: Turn) -> None:
    assert not any(isinstance(command, Forward) for command in turn.commands)


@then("the assistant says nothing yet")
def claude_says_nothing_yet(turn: Turn) -> None:
    assert not any(isinstance(command, Synthesize) for command in turn.commands)


@then(parsers.parse('the assistant hears "{words}" with an acknowledgement to come'))
def claude_hears_with_an_acknowledgement(turn: Turn, words: str) -> None:
    assert (forwarded(turn).text, forwarded(turn).acknowledging) == (words, True)


@then(parsers.parse('the assistant hears "{words}" with no acknowledgement to come'))
def claude_hears_without_an_acknowledgement(turn: Turn, words: str) -> None:
    assert (forwarded(turn).text, forwarded(turn).acknowledging) == (words, False)


@then(parsers.parse('the bridge acknowledges "{words}"'))
def the_bridge_acknowledges(turn: Turn, words: str) -> None:
    assert Acknowledge(words=words) in turn.commands


@then("the bridge acknowledges nothing")
def the_bridge_acknowledges_nothing(turn: Turn) -> None:
    assert acknowledgements(turn.commands) == ()


@then(parsers.parse('the assistant starts saying "{sentence}"'))
def claude_starts_saying(turn: Turn, sentence: str) -> None:
    assert any(isinstance(command, Synthesize) and command.sentence == sentence for command in turn.commands)


@then("the hold music waits for the end of that voice")
def the_hold_music_waits_for_the_end_of_that_voice(turn: Turn) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitHold)] == [1.0]


@then("the bridge waits for the assistant to answer")
def the_bridge_waits_for_claude_code_to_answer(turn: Turn) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitAnswer)] == [10.0]


@then("the bridge does not wait for the assistant to answer")
def the_bridge_does_not_wait_for_claude_code_to_answer(turn: Turn) -> None:
    assert not any(isinstance(command, AwaitAnswer) for command in turn.commands)


@then("the bridge says that the assistant does not answer")
def the_bridge_says_that_claude_code_does_not_answer(turn: Turn) -> None:
    assert any(isinstance(command, Synthesize) and command.sentence == UNANSWERED for command in turn.commands)


@then("the assistant no longer counts as working")
def claude_no_longer_counts_as_working(turn: Turn) -> None:
    assert not turn.state.working


@then("the bridge waits for the hold music")
def the_bridge_waits_for_the_hold_music(turn: Turn) -> None:
    assert any(isinstance(command, AwaitHold) for command in turn.commands)


@then("the bridge waits for the hold music from now on")
def the_bridge_waits_for_the_hold_music_from_now_on(turn: Turn) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitHold)] == [0.0]


@then("the hold music is not stopped again")
def the_hold_music_is_not_stopped_again(turn: Turn) -> None:
    assert StopHoldMusic() not in turn.commands


@then("the bridge waits for no hold music")
def the_bridge_waits_for_no_hold_music(turn: Turn) -> None:
    assert not any(isinstance(command, AwaitHold) for command in turn.commands)


@then("the hold music starts")
def the_hold_music_starts(turn: Turn) -> None:
    assert turn.commands == (StartHoldMusic(),)


@then("the hold music stops")
def the_hold_music_stops(turn: Turn) -> None:
    assert StopHoldMusic() in turn.commands


@then("the hold music stops before the assistant speaks")
def the_hold_music_stops_before_claude_speaks(turn: Turn) -> None:
    assert kinds(turn.commands[:2]) == (StopHoldMusic, Play)


def leaves(turn: Turn) -> tuple[Leave, ...]:
    return tuple(command for command in turn.commands if isinstance(command, Leave))


@then("the bridge leaves when that voice ends")
def the_bridge_leaves_when_that_voice_ends(turn: Turn) -> None:
    assert leaves(turn) == (Leave(until=SILENT_AT + 1.0),)


@then("the bridge leaves at once")
def the_bridge_leaves_at_once(turn: Turn) -> None:
    assert leaves(turn) == (Leave(until=0.0),)


@then("the bridge does not leave yet")
def the_bridge_does_not_leave_yet(turn: Turn) -> None:
    assert leaves(turn) == ()


@then("the session goes on")
def the_session_goes_on(turn: Turn) -> None:
    assert not turn.state.ending


def announcements(commands: tuple[Command, ...]) -> tuple[Announce, ...]:
    return tuple(command for command in commands if isinstance(command, Announce))


def position(commands: tuple[Command, ...], kind: type[Command]) -> int:
    return next(index for index, command in enumerate(commands) if isinstance(command, kind))


@then(parsers.parse("the bridge announces {count:d} at work only"))
def the_bridge_announces_only(turn: Turn, count: int) -> None:
    assert announcements(turn.commands) == (Announce(at_work=count),)


@then(parsers.parse("the bridge announces {count:d} at work"))
def the_bridge_announces(turn: Turn, count: int) -> None:
    assert Announce(at_work=count) in turn.commands


@then("the bridge announces nothing")
def the_bridge_announces_nothing(turn: Turn) -> None:
    assert announcements(turn.commands) == ()


@then("the announcement follows the assistant's voice")
def the_announcement_follows_claudes_voice(turn: Turn) -> None:
    assert position(turn.commands, Play) < position(turn.commands, Announce)


@then("the announcement follows the acknowledgement")
def the_announcement_follows_the_acknowledgement(turn: Turn) -> None:
    assert position(turn.commands, Acknowledge) < position(turn.commands, Announce)


@then("the hold music stops before the announcement")
def the_hold_music_stops_before_the_announcement(turn: Turn) -> None:
    assert turn.commands[:2] == (StopHoldMusic(), Announce(at_work=2))


@when(parsers.parse('the assistant plays the recording "{name}"'), target_fixture="turn")
def claude_plays_the_recording(turn: Turn, name: str) -> Turn:
    return after(turn, Asked(sentences=(recording(name),), ending=False))


@given(parsers.parse('the assistant played the recording "{name}"'), target_fixture="turn")
def claude_played_the_recording(turn: Turn, name: str) -> Turn:
    return claude_plays_the_recording(turn, name)


@given(parsers.parse('the assistant is playing the recording "{name}"'), target_fixture="turn")
def claude_is_playing_the_recording(name: str) -> Turn:
    asked = after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        Asked(sentences=(recording(name),), ending=False),
    )
    return whole_voice(asked, ticket=synthesizing_ticket(asked), pcm=RECORDED, duration=3.0, at=0.0)


@given(parsers.parse('the assistant is playing the recording "{name}" for {seconds:g} s'), target_fixture="turn")
def claude_is_playing_the_recording_for(name: str, seconds: float) -> Turn:
    asked = after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        Asked(sentences=(recording(name),), ending=False),
    )
    return whole_voice(asked, ticket=synthesizing_ticket(asked), pcm=RECORDED, duration=seconds, at=0.0)


@given(parsers.parse('the assistant is replying "{sentence}" then the recording "{name}"'), target_fixture="turn")
def claude_is_replying_then_the_recording(sentence: str, name: str) -> Turn:
    asked = after(
        Turn(
            state=new_conversation(
                voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0
            )
        ),
        Asked(sentences=(sentence, recording(name)), ending=False),
    )
    return whole_voice(asked, ticket=synthesizing_ticket(asked), pcm=b"", duration=3.0, at=0.0)


@given(parsers.parse("the clip paused under the speaker at {at:g} s"), target_fixture="turn")
def the_clip_paused(turn: Turn, at: float) -> Turn:
    return after(turn, PlaybackPaused(at=at))


@given(parsers.parse("the clip resumed at {at:g} s"), target_fixture="turn")
def the_clip_resumed(turn: Turn, at: float) -> Turn:
    return the_clip_resumes(turn, at)


@when(parsers.parse("the clip resumes at {at:g} s"), target_fixture="turn")
def the_clip_resumes(turn: Turn, at: float) -> Turn:
    return after(turn, PlaybackResumed(at=at))


@given(parsers.parse('the first piece of the recording "{name}" was ready'), target_fixture="turn")
def the_first_piece_of_the_recording_was_ready(turn: Turn, name: str) -> Turn:
    return first_piece(turn, recording(name))


@given(parsers.parse('the rest of the recording "{name}" arrived'), target_fixture="turn")
def the_rest_of_the_recording_arrived(turn: Turn, name: str) -> Turn:
    return the_rest_of_the_voice_arrives(turn, recording(name))


@given(parsers.parse('the recording "{name}" was ready'), target_fixture="turn")
def the_recording_was_ready(turn: Turn, name: str) -> Turn:
    return the_recording_is_ready(turn, name)


@when(parsers.parse('the recording "{name}" is ready'), target_fixture="turn")
def the_recording_is_ready(turn: Turn, name: str) -> Turn:
    assert turn.state.synthesizing is not None
    assert turn.state.synthesizing.sentence == recording(name)
    return whole_voice(turn, ticket=synthesizing_ticket(turn), pcm=b"voice", duration=1.0, at=SILENT_AT)


@then("the recording plays as a clip asked")
def the_recording_plays_as_a_clip(turn: Turn) -> None:
    assert Play(pcm=b"voice", clip=True) in turn.commands


@then(parsers.parse('the assistant does not say the recording "{name}" again'))
def claude_does_not_say_the_recording_again(turn: Turn, name: str) -> None:
    assert not any(isinstance(command, Synthesize) and command.sentence == recording(name) for command in turn.commands)


@then(parsers.parse('the assistant starts saying the recording "{name}"'))
def claude_starts_saying_the_recording(turn: Turn, name: str) -> None:
    assert Synthesize(ticket=synthesizing_ticket(turn), sentence=recording(name)) in turn.commands


@then(parsers.parse('the assistant still has to say "{first}" and "{second}" before the recording "{name}"'))
def claude_still_has_to_say_then_the_recording(turn: Turn, first: str, second: str, name: str) -> None:
    assert unspoken(turn.state) == (first, second, recording(name))


def approving(turn: Turn, words: str, at: float) -> Turn:
    return after(
        turn, Transcribed(ordered=None, text=words, at=at, approving=True, noise=False, stops=False, answered=False)
    )


@given(parsers.parse('the speaker approved with "{words}"'), target_fixture="turn")
def the_speaker_approved(turn: Turn, words: str) -> Turn:
    return approving(turn, words, SPEAKING_AT)


@when(parsers.parse('the speaker approves with "{words}"'), target_fixture="turn")
def the_speaker_approves(turn: Turn, words: str) -> Turn:
    return approving(turn, words, SPEAKING_AT)


@when(parsers.parse('the speaker approves with "{words}" over the acknowledgement'), target_fixture="turn")
def the_speaker_approves_over_the_acknowledgement(turn: Turn, words: str) -> Turn:
    return approving(turn, words, OVER_THE_ACKNOWLEDGEMENT)


@given(parsers.parse('the speaker said "{words}" over the voice'), target_fixture="turn")
def the_speaker_said_over_the_voice(turn: Turn, words: str) -> Turn:
    return after(turn, plain_words(words, at=SPEAKING_AT))


@when(parsers.parse('the speaker says "{words}" over the voice'), target_fixture="turn")
def the_speaker_says_over_the_voice(turn: Turn, words: str) -> Turn:
    return after(turn, plain_words(words, at=SPEAKING_AT))


@given(parsers.parse('the speaker said "{words}" over the acknowledgement'), target_fixture="turn")
def the_speaker_said_over_the_acknowledgement(turn: Turn, words: str) -> Turn:
    return after(
        turn,
        plain_words(words, at=OVER_THE_ACKNOWLEDGEMENT),
    )


@when(parsers.parse('the speaker says "{words}" over the acknowledgement'), target_fixture="turn")
def the_speaker_says_over_the_acknowledgement(turn: Turn, words: str) -> Turn:
    return after(
        turn,
        plain_words(words, at=OVER_THE_ACKNOWLEDGEMENT),
    )


@when("the speaker's voice is detected over the acknowledgement", target_fixture="turn")
def the_speakers_voice_is_detected_over_the_acknowledgement(turn: Turn) -> Turn:
    return after(turn, VoiceDetected(at=OVER_THE_ACKNOWLEDGEMENT))


@given(
    parsers.re(r"the (?:acknowledgement|announcement|notification) played for (?P<duration>[\d.]+) s"),
    target_fixture="turn",
)
def a_clip_played(turn: Turn, duration: str) -> Turn:
    return after(turn, Interjected(duration=float(duration), at=SILENT_AT))


@when(parsers.re(r"the (?:acknowledgement|announcement) plays for (?P<duration>[\d.]+) s"), target_fixture="turn")
def the_acknowledgement_plays(turn: Turn, duration: str) -> Turn:
    return after(turn, Interjected(duration=float(duration), at=SILENT_AT))


@then("the acknowledgement stops")
def the_acknowledgement_stops(turn: Turn) -> None:
    assert StopPlaying(heard_at=OVER_THE_ACKNOWLEDGEMENT) in turn.commands


@then("the acknowledgement is not stopped")
def the_acknowledgement_is_not_stopped(turn: Turn) -> None:
    assert not any(isinstance(command, StopPlaying) for command in turn.commands)


@then("the hold music does not start")
def the_hold_music_does_not_start(turn: Turn) -> None:
    assert StartHoldMusic() not in turn.commands


@then(parsers.parse("the bridge waits for the hold music for {seconds:f} s"))
def the_bridge_waits_for_the_hold_music_for(turn: Turn, seconds: float) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitHold)] == [seconds]


@given("a program cut the bridge off", target_fixture="turn")
def a_program_cut_the_bridge_off(turn: Turn) -> Turn:
    return after(turn, CutAsked(at=CUT_AT))


@when("a program cuts the bridge off", target_fixture="turn")
def a_program_cuts_the_bridge_off(turn: Turn) -> Turn:
    return after(turn, CutAsked(at=CUT_AT))


@then("everything the bridge plays stops at the cut")
def everything_the_bridge_plays_stops(turn: Turn) -> None:
    assert CutOff(at=CUT_AT) in turn.commands


@then("the assistant's tools are refused")
def the_assistants_tools_are_refused(turn: Turn) -> None:
    assert RefuseTools() in turn.commands


@then("the assistant is told that its reply was cut off")
def the_assistant_is_told_that_its_reply_was_cut_off(turn: Turn) -> None:
    assert Tell(news=BridgeCut(talking=True)) in turn.commands


@then("the assistant is told that the bridge was cut off while silent")
def the_assistant_is_told_that_the_bridge_was_cut_off_while_silent(turn: Turn) -> None:
    assert Tell(news=BridgeCut(talking=False)) in turn.commands


def notification_ticket(turn: Turn, sentence: str) -> int:
    return dict(turn.notifications)[sentence]


def asked_to_say(turn: Turn, sentence: str, kind: str) -> Turn:
    return after(turn, NotificationAsked(sentence=sentence, kind=kind, expires_after=EXPIRY))


@given(parsers.parse('a program asked to say "{sentence}" as a {kind}'), target_fixture="turn")
def a_program_asked_to_say(turn: Turn, sentence: str, kind: str) -> Turn:
    return asked_to_say(turn, sentence, kind)


@when(parsers.parse('a program asks to say "{sentence}" as a {kind}'), target_fixture="turn")
def a_program_asks_to_say(turn: Turn, sentence: str, kind: str) -> Turn:
    return asked_to_say(turn, sentence, kind)


def notification_voiced(turn: Turn, sentence: str) -> Turn:
    return after(turn, NotificationVoiced(ticket=notification_ticket(turn, sentence), pcm=NOTICE))


@given(parsers.parse('the voice of the notification "{sentence}" was ready'), target_fixture="turn")
def the_voice_of_the_notification_was_ready(turn: Turn, sentence: str) -> Turn:
    return notification_voiced(turn, sentence)


@when(parsers.parse('the voice of the notification "{sentence}" is ready'), target_fixture="turn")
def the_voice_of_the_notification_is_ready(turn: Turn, sentence: str) -> Turn:
    return notification_voiced(turn, sentence)


@when(parsers.parse('the voice of the notification "{sentence}" fails'), target_fixture="turn")
def the_voice_of_the_notification_fails(turn: Turn, sentence: str) -> Turn:
    return after(turn, NotificationUnvoiced(ticket=notification_ticket(turn, sentence)))


@given(parsers.parse('the notification "{sentence}" expired'), target_fixture="turn")
def the_notification_expired(turn: Turn, sentence: str) -> Turn:
    return after(turn, NotificationExpired(ticket=notification_ticket(turn, sentence)))


@when(parsers.parse('the notification "{sentence}" expires'), target_fixture="turn")
def the_notification_expires(turn: Turn, sentence: str) -> Turn:
    return after(turn, NotificationExpired(ticket=notification_ticket(turn, sentence)))


def notifications_said(commands: tuple[Command, ...]) -> list[str]:
    return [command.sentence for command in commands if isinstance(command, SayNotification)]


@then(parsers.parse('the bridge voices the notification "{sentence}"'))
def the_bridge_voices_the_notification(turn: Turn, sentence: str) -> None:
    assert VoiceNotification(ticket=notification_ticket(turn, sentence), sentence=sentence) in turn.commands


@then(parsers.parse("the notification waits for a pause at most {seconds:f} s"))
def the_notification_waits_at_most(turn: Turn, seconds: float) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitExpiry)] == [seconds]


@then(parsers.parse('the bridge says the notification "{sentence}"'))
def the_bridge_says_the_notification(turn: Turn, sentence: str) -> None:
    assert SayNotification(sentence=sentence, pcm=NOTICE) in turn.commands


@then("the bridge says no notification")
def the_bridge_says_no_notification(turn: Turn) -> None:
    assert notifications_said(turn.commands) == []


@then(parsers.parse('the bridge says "{first}" then "{second}"'))
def the_bridge_says_in_order(turn: Turn, first: str, second: str) -> None:
    assert notifications_said(turn.commands) == [first, second]


@then(parsers.parse("the assistant is told that a {kind} notification was said"))
def the_assistant_is_told_a_notification_was_said(turn: Turn, kind: str) -> None:
    assert Tell(news=NotificationSaid(kind=kind)) in turn.commands


@then(parsers.parse("the assistant is told that a {kind} notification was never said"))
def the_assistant_is_told_a_notification_was_never_said(turn: Turn, kind: str) -> None:
    assert Tell(news=NotificationMissed(kind=kind)) in turn.commands


@then("the notification follows the acknowledgement")
def the_notification_follows_the_acknowledgement(turn: Turn) -> None:
    assert position(turn.commands, Acknowledge) < position(turn.commands, SayNotification)


@then("the notification follows the assistant's voice")
def the_notification_follows_the_assistants_voice(turn: Turn) -> None:
    assert position(turn.commands, Play) < position(turn.commands, SayNotification)


@then("the hold music stops before the notification")
def the_hold_music_stops_before_the_notification(turn: Turn) -> None:
    assert turn.commands[:2] == (StopHoldMusic(), SayNotification(sentence="Your tea is ready.", pcm=NOTICE))


RELOADED = (
    "reloaded with a settle of {settle:f} s, music after {delay:f} s and an answer awaited for {unanswered_after:f} s"
)


def reloaded(turn: Turn, settle: float, delay: float, unanswered_after: float) -> Turn:
    return after(turn, Reconfigured(settle=settle, hold_music_delay=delay, unanswered_after=unanswered_after))


@given(parsers.parse(f"the settings were {RELOADED}"), target_fixture="turn")
def the_settings_were_reloaded(turn: Turn, settle: float, delay: float, unanswered_after: float) -> Turn:
    return reloaded(turn, settle, delay, unanswered_after)


@when(parsers.parse(f"the settings are {RELOADED}"), target_fixture="turn")
def the_settings_are_reloaded(turn: Turn, settle: float, delay: float, unanswered_after: float) -> Turn:
    return reloaded(turn, settle, delay, unanswered_after)


@then(parsers.parse("the bridge waits for {seconds:f} s of silence"))
def the_bridge_waits_for_silence(turn: Turn, seconds: float) -> None:
    assert [command.lasting for command in turn.commands if isinstance(command, AwaitSilence)] == [seconds]


@then(parsers.parse("the bridge waits {seconds:f} s for the assistant to answer"))
def the_bridge_waits_for_the_assistant_for(turn: Turn, seconds: float) -> None:
    assert [command.after for command in turn.commands if isinstance(command, AwaitAnswer)] == [seconds]


@given("the bridge rebuilt its voice", target_fixture="turn")
def the_bridge_rebuilt_its_voice(turn: Turn) -> Turn:
    return after(turn, Rebuilt())


@when("the bridge has rebuilt its voice", target_fixture="turn")
def the_bridge_has_rebuilt_its_voice(turn: Turn) -> Turn:
    return after(turn, Rebuilt())


@then("the bridge takes the rebuilt voice")
def the_bridge_takes_the_rebuilt_voice(turn: Turn) -> None:
    assert TakeRebuilt() in turn.commands


@then(parsers.re("the bridge does not take the rebuilt voice (?:yet|again)"))
def the_bridge_does_not_take_the_rebuilt_voice(turn: Turn) -> None:
    assert TakeRebuilt() not in turn.commands


@given("the bridge started before the voice", target_fixture="turn")
def the_bridge_started_before_the_voice() -> Turn:
    return Turn(
        state=new_conversation(voice_ready=False, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0)
    )


@given("the voice is loading", target_fixture="turn")
def the_voice_is_loading() -> Turn:
    return after(the_bridge_started_before_the_voice(), VoiceLoading())


@when("the voice is found loading", target_fixture="turn")
def the_voice_is_found_loading(turn: Turn) -> Turn:
    return after(turn, VoiceLoading())


@when("the voice becomes ready", target_fixture="turn")
def the_voice_becomes_ready(turn: Turn) -> Turn:
    return after(turn, VoiceReady(sentences=(READY_TO_START,)))


@given("the voice became ready", target_fixture="turn")
def the_voice_became_ready(turn: Turn) -> Turn:
    readied = the_voice_becomes_ready(turn)
    return whole_voice(readied, ticket=synthesizing_ticket(readied), pcm=b"", duration=1.0, at=0.0)


@then(parsers.parse('the bridge drops "{words}"'))
def the_bridge_drops(turn: Turn, words: str) -> None:
    assert turn.commands == (Dropped(text=words),)


@then("the bridge says that the voice is starting")
def the_bridge_says_that_the_voice_is_starting(turn: Turn) -> None:
    assert SayVoiceStarting() in turn.commands


@then("the startup music starts after the notice")
def the_startup_music_starts_after_the_notice(turn: Turn) -> None:
    assert turn.commands == (SayVoiceStarting(), StartStartupMusic())


@then("the startup music stops")
def the_startup_music_stops(turn: Turn) -> None:
    assert StopStartupMusic() in turn.commands
