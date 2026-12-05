from functools import reduce

from aican.features.conversation.domain.turn_taking import (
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
    Leave,
    NotificationAsked,
    Play,
    SilenceLasted,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    Spoken,
    StopHoldMusic,
    StopPlaying,
    SynthesisFailed,
    Synthesize,
    Synthesized,
    Transcribed,
    Voiced,
    VoiceDetected,
    VoiceNotification,
    WarnVoiceLost,
    new_conversation,
    step,
    unspoken,
)


def plain_words(text: str, *, at: float) -> Transcribed:
    return Transcribed(ordered=None, text=text, at=at, noise=False, stops=False, answered=False, approving=False)


LATER = 100.0
FIRST = "First sentence, long enough."
SECOND = "Second sentence, long enough."
SOUND = b"\x01\x00" * 48000


def voice(*, ticket: int, pcm: bytes, duration: float, at: float) -> tuple[Event, Event]:
    return Voiced(ticket=ticket, pcm=pcm, duration=duration, at=at), Synthesized(ticket=ticket, at=at)


HEARD = voice(ticket=0, pcm=SOUND, duration=1.0, at=0.5)


type History = tuple[Conversation, tuple[Command, ...]]


def advance(history: History, event: Event) -> History:
    state, commands = step(history[0], event)
    return state, (*history[1], *commands)


def converse(*events: Event) -> History:
    return reduce(
        advance,
        events,
        (new_conversation(voice_ready=True, settle=0.0, hold_music_delay=0.0, unanswered=(), unanswered_after=0.0), ()),
    )


def state_after(*events: Event) -> Conversation:
    return converse(*events)[0]


def commands_of(*events: Event) -> tuple[Command, ...]:
    return converse(*events)[1]


def last_commands(*events: Event) -> tuple[Command, ...]:
    return step(state_after(*events[:-1]), events[-1])[1]


def test_asking_starts_synthesizing_the_first_sentence() -> None:
    assert commands_of(Asked(sentences=(FIRST, SECOND), ending=False)) == (Synthesize(ticket=0, sentence=FIRST),)


def test_the_first_piece_of_a_voice_is_played() -> None:
    assert Play(pcm=SOUND, clip=False) in last_commands(
        Asked(sentences=(FIRST,), ending=False), Voiced(ticket=0, pcm=SOUND, duration=1.0, at=10.0)
    )


def test_the_next_sentence_is_synthesized_once_the_previous_one_is_ready() -> None:
    assert Synthesize(ticket=1, sentence=SECOND) in last_commands(
        Asked(sentences=(FIRST, SECOND), ending=False), *voice(ticket=0, pcm=SOUND, duration=1.0, at=10.0)
    )


def test_a_failed_synthesis_moves_on_to_the_next_sentence() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), SynthesisFailed(ticket=0)) == (
        WarnVoiceLost(),
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_noise_after_an_interruption_only_resumes_speaking() -> None:
    assert last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        Transcribed(
            ordered=None, text="Thank you.", at=LATER, noise=True, stops=False, answered=False, approving=False
        ),
    ) == (Synthesize(ticket=1, sentence=FIRST),)


def test_repeated_interruptions_keep_the_first_saved_sentences() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            VoiceDetected(at=1.1),
            Transcribed(
                ordered=None, text="Thank you.", at=LATER, noise=True, stops=False, answered=False, approving=False
            ),
        )
    ) == (FIRST,)


def test_interrupting_mid_playback_resumes_the_sentence_being_played() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=2.0, at=100.0),
            VoiceDetected(at=101.0),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (FIRST,)


def test_finished_sentences_are_not_resumed() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
                VoiceDetected(at=105.0),
                Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
            )
        )
        == ()
    )


def test_a_reply_asked_during_an_interruption_waits_behind_the_reply_it_cut() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Asked(sentences=(SECOND,), ending=False),
            VoiceDetected(at=1.5),
            Transcribed(
                ordered=None, text="Thank you.", at=LATER, noise=True, stops=False, answered=False, approving=False
            ),
        )
    ) == (FIRST, SECOND)


def test_repeated_interruptions_do_not_duplicate_the_sentence_being_synthesized() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            VoiceDetected(at=1.1),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (FIRST,)


def test_a_synthesis_finished_after_an_interruption_is_not_played() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Voiced(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
        == ()
    )


def test_a_synthesis_failed_after_an_interruption_changes_nothing() -> None:
    assert (
        last_commands(Asked(sentences=(FIRST,), ending=False), *HEARD, VoiceDetected(at=1.0), SynthesisFailed(ticket=0))
        == ()
    )


def test_voice_exactly_when_the_last_sentence_ends_does_not_interrupt() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
            VoiceDetected(at=101.0),
        )
        == ()
    )


def test_a_late_synthesis_is_not_played_while_another_one_is_under_way() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
            Voiced(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
        == ()
    )


def test_a_sentence_ending_exactly_at_an_interruption_is_not_saved() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=100.0),
            VoiceDetected(at=101.0),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (SECOND,)


def test_a_sentence_playing_at_an_interruption_is_saved_only_once() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=0, pcm=SOUND, duration=2.0, at=100.0),
            VoiceDetected(at=101.0),
            VoiceDetected(at=101.5),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (FIRST,)


def forwarded(*events: Event) -> tuple[Forward, ...]:
    return tuple(command for command in commands_of(*events) if isinstance(command, Forward))


def interruptions(*events: Event) -> list[bool]:
    return [forward.interrupted for forward in forwarded(*events)]


def pieces(*events: Event) -> list[int]:
    return [forward.pieces for forward in forwarded(*events)]


def test_speech_after_a_resumed_reply_is_not_marked_as_an_interruption() -> None:
    assert interruptions(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        Transcribed(ordered=None, text="Yes.", at=LATER, approving=True, noise=False, stops=False, answered=False),
        SilenceLasted(ticket=0, at=2.0),
    ) == [False]


def test_a_resumed_reply_is_not_resumed_twice() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (FIRST,)


def test_words_after_a_forwarded_interruption_are_not_marked_as_an_interruption() -> None:
    assert interruptions(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        plain_words("Wait.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        plain_words("Again.", at=LATER),
        SilenceLasted(ticket=2, at=3.0),
    ) == [True, False]


def test_a_forward_counts_the_pieces_it_joins() -> None:
    assert pieces(
        plain_words("I would like...", at=LATER),
        plain_words("a ticket.", at=LATER),
        SilenceLasted(ticket=1, at=2.0),
    ) == [2]


def test_a_transcript_without_its_start_does_not_hide_words_still_being_said() -> None:
    assert (
        forwarded(
            plain_words("I would like...", at=LATER),
            SpeechStarted(at=1.0),
            SpeechStarted(at=2.0),
            plain_words("a ticket.", at=LATER),
            SilenceLasted(ticket=1, at=3.0),
        )
        == ()
    )


def test_a_reply_dropped_by_speech_never_comes_back() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
                Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
            )
        )
        == ()
    )


def test_a_reply_dropped_by_speech_does_not_come_back_after_a_later_noise() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST,), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
                SilenceLasted(ticket=0, at=2.0),
                VoiceDetected(at=3.0),
                Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
            )
        )
        == ()
    )


def test_a_silence_heard_twice_forwards_the_words_once() -> None:
    assert (
        len(
            forwarded(
                plain_words("Hello.", at=LATER),
                SilenceLasted(ticket=0, at=2.0),
                SilenceLasted(ticket=0, at=2.0),
            )
        )
        == 1
    )


def test_the_silence_is_counted_from_the_end_of_the_voice() -> None:
    assert last_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0),
        plain_words("Hello.", at=LATER),
    ) == (AwaitSilence(ticket=0, until=3.0, lasting=0.0),)


def test_a_dismissed_sound_does_not_move_the_end_of_the_voice() -> None:
    assert last_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0),
        plain_words("Hello.", at=LATER),
        SpeechStarted(at=3.5),
        SoundDismissed(),
    ) == (AwaitSilence(ticket=1, until=3.0, lasting=0.0),)


THIRD = "Third sentence, long enough."


def announced(*events: Event) -> tuple[Event, ...]:
    return (
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=0.5, at=0.0),
        AssistantBusy(at=0.0),
        *events,
    )


def test_the_hold_music_is_stopped_only_once() -> None:
    assert StopHoldMusic() not in last_commands(
        *announced(
            HoldLasted(ticket=0),
            Asked(sentences=(FIRST,), ending=False),
            *voice(ticket=1, pcm=SOUND, duration=1.0, at=10.0),
            Asked(sentences=(SECOND,), ending=False),
            *voice(ticket=2, pcm=SOUND, duration=1.0, at=20.0),
        )
    )


def test_the_hold_music_starts_only_once_for_a_wait() -> None:
    assert last_commands(*announced(HoldLasted(ticket=0), HoldLasted(ticket=0))) == ()


def test_words_forwarded_while_claude_works_bring_the_hold_music_back_at_once() -> None:
    assert AwaitHold(ticket=2, after=0.0) in last_commands(
        *announced(
            plain_words("And the logs too.", at=LATER),
            SilenceLasted(ticket=1, at=2.0),
        )
    )


def test_the_speaker_talking_after_the_announcement_cancels_the_coming_hold_music() -> None:
    assert last_commands(*announced(VoiceDetected(at=2.0), HoldLasted(ticket=0))) == ()


def test_words_before_the_goodbye_is_voiced_keep_the_session_going() -> None:
    assert not any(
        isinstance(command, Leave)
        for command in last_commands(
            Asked(sentences=("Goodbye.",), ending=True),
            plain_words("Wait.", at=LATER),
            SilenceLasted(ticket=0, at=1.0),
            *voice(ticket=0, pcm=SOUND, duration=1.0, at=2.0),
        )
    )


def test_words_drop_every_sentence_of_the_reply_they_cut() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST, SECOND, THIRD), ending=False),
                *HEARD,
                VoiceDetected(at=1.0),
                plain_words("Wait.", at=LATER),
            )
        )
        == ()
    )


def test_a_reply_after_an_interruption_is_scheduled_after_its_own_start() -> None:
    assert AwaitHold(ticket=2, after=1.0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        VoiceDetected(at=1.0),
        plain_words("Wait.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=1, pcm=SOUND, duration=1.0, at=1.25),
    )


def test_a_reply_arriving_after_an_interruption_waits_for_the_speakers_words() -> None:
    assert (
        last_commands(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Asked(sentences=(SECOND,), ending=False),
        )
        == ()
    )


def test_a_reply_heard_before_the_speakers_words_does_not_make_the_next_one_cuttable() -> None:
    assert StopPlaying(heard_at=3.0) not in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        plain_words("And then?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        Asked(sentences=(SECOND,), ending=False),
        VoiceDetected(at=3.0),
    )


def test_stopping_the_hold_music_leaves_it_off() -> None:
    assert (
        state_after(
            *announced(
                HoldLasted(ticket=0),
                Asked(sentences=(FIRST,), ending=False),
                *voice(ticket=1, pcm=SOUND, duration=1.0, at=10.0),
                AssistantIdle(),
            )
        ).holding
        is False
    )


def test_forwarding_the_words_leaves_the_bridge_no_longer_hearing_and_the_next_reply_unheard() -> None:
    state = state_after(
        Asked(sentences=(FIRST,), ending=False),
        *HEARD,
        plain_words("Hello.", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )
    assert (state.hearing, state.reply_heard) == (False, False)


PATIENT = new_conversation(voice_ready=True, settle=1.25, hold_music_delay=2.0, unanswered=(), unanswered_after=0.0)


def patient_commands(*events: Event) -> tuple[Command, ...]:
    return reduce(advance, events, (PATIENT, ()))[1]


def test_the_silence_lasts_the_settle_after_the_end_of_the_voice() -> None:
    assert patient_commands(
        SpeechStarted(at=1.0),
        SpeechEnded(at=3.0),
        plain_words("Hello.", at=LATER),
    )[-1] == (AwaitSilence(ticket=0, until=4.25, lasting=1.25))


def test_the_whole_settle_is_awaited_when_the_end_of_the_voice_is_unknown() -> None:
    assert patient_commands(plain_words("Hello.", at=LATER)) == (AwaitSilence(ticket=0, until=None, lasting=1.25),)


def test_the_hold_music_waits_its_delay_after_the_reply() -> None:
    assert patient_commands(
        AssistantBusy(at=0.0),
        Asked(sentences=("Looking.",), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=0.5, at=0.0),
    )[-1] == AwaitHold(ticket=1, after=2.5)


def test_a_stop_drops_the_sentences_still_waiting_for_their_voice() -> None:
    assert (
        unspoken(
            state_after(
                Asked(sentences=(FIRST, SECOND, "Third."), ending=False),
                *HEARD,
                Transcribed(
                    ordered=None, text="Stop.", at=1.0, stops=True, noise=False, answered=False, approving=False
                ),
            )
        )
        == ()
    )


def test_words_given_to_a_silent_claude_bring_the_music_after_its_delay_alone() -> None:
    assert AwaitHold(ticket=1, after=0.0) in last_commands(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )


def test_words_given_after_claude_s_voice_ended_bring_the_music_after_its_delay_alone() -> None:
    assert AwaitHold(ticket=1, after=0.0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        *voice(ticket=0, pcm=SOUND, duration=1.0, at=0.0),
        plain_words("And then?", at=LATER),
        SilenceLasted(ticket=0, at=5.0),
    )


def piece(ticket: int, at: float, duration: float = 1.0) -> Voiced:
    return Voiced(ticket=ticket, pcm=SOUND, duration=duration, at=at)


def ends_of_playing(*events: Event) -> list[float]:
    return [scheduled.ends_at for scheduled in state_after(*events).playing]


def test_a_later_piece_of_a_voice_is_played_too() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=10.5)) == (
        Play(pcm=SOUND, clip=False),
    )


def test_a_later_piece_plays_after_the_pieces_before_it() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=10.5), Synthesized(ticket=0, at=11.0)
    ) == [12.0]


def test_a_piece_arriving_after_the_voice_ran_out_plays_from_its_arrival() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST,), ending=False), piece(0, at=10.0), piece(0, at=15.0), Synthesized(ticket=0, at=15.0)
    ) == [16.0]


def syntheses_ordered(commands: tuple[Command, ...]) -> list[Synthesize]:
    return [command for command in commands if isinstance(command, Synthesize)]


def test_the_next_sentence_waits_for_the_whole_voice_of_the_one_before() -> None:
    assert syntheses_ordered(last_commands(Asked(sentences=(FIRST, SECOND), ending=False), piece(0, at=1.0))) == []


def test_a_piece_of_a_voice_no_longer_awaited_is_not_played() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(5, at=1.0)) == ()


def test_the_end_of_a_voice_no_longer_awaited_changes_nothing() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), Synthesized(ticket=5, at=1.0)) == ()


def test_a_voice_that_ends_without_a_piece_is_skipped_for_the_next_sentence() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), Synthesized(ticket=0, at=1.0)) == (
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_an_interruption_cancels_the_synthesis_under_way() -> None:
    assert last_commands(Asked(sentences=(FIRST, SECOND), ending=False), *HEARD, VoiceDetected(at=1.0)) == (
        CancelSynthesis(ticket=1),
        StopPlaying(heard_at=1.0),
    )


def test_an_interruption_cancels_a_voice_still_arriving() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), piece(0, at=0.5), VoiceDetected(at=1.0)) == (
        CancelSynthesis(ticket=0),
        StopPlaying(heard_at=1.0),
    )


def test_an_interruption_saves_the_sentence_whose_voice_was_still_arriving() -> None:
    assert unspoken(
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False),
            piece(0, at=0.5),
            VoiceDetected(at=1.0),
            Transcribed(ordered=None, text="", at=LATER, noise=True, stops=False, answered=False, approving=False),
        )
    ) == (FIRST, SECOND)


def test_a_stop_cancels_the_synthesis_under_way() -> None:
    assert CancelSynthesis(ticket=0) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.5),
        Transcribed(ordered=None, text="Stop.", at=1.0, stops=True, noise=False, answered=False, approving=False),
    )


def test_a_first_piece_ready_while_the_speaker_talks_cancels_its_synthesis() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=False), VoiceDetected(at=0.0), piece(0, at=0.5)) == (
        CancelSynthesis(ticket=0),
    )


def test_a_later_piece_plays_while_words_of_approval_heard_over_it_are_transcribed() -> None:
    assert last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.0),
        Transcribed(ordered=None, text="Yes.", at=LATER, approving=True, noise=False, stops=False, answered=False),
        piece(0, at=0.5),
    ) == (Play(pcm=SOUND, clip=False),)


def test_a_goodbye_failing_partway_leaves_once_what_was_voiced_has_played() -> None:
    assert last_commands(Asked(sentences=(FIRST,), ending=True), piece(0, at=10.0), SynthesisFailed(ticket=0)) == (
        WarnVoiceLost(),
        Leave(until=11.0),
    )


def test_a_voice_failing_partway_moves_on_to_the_next_sentence() -> None:
    assert last_commands(
        Asked(sentences=(FIRST, SECOND), ending=False), piece(0, at=10.0), SynthesisFailed(ticket=0)
    ) == (
        WarnVoiceLost(),
        Synthesize(ticket=1, sentence=SECOND),
    )


def test_a_first_piece_ready_while_the_speaker_talks_puts_its_sentence_back_once() -> None:
    assert unspoken(state_after(Asked(sentences=(FIRST,), ending=False), VoiceDetected(at=0.0), piece(0, at=0.5))) == (
        FIRST,
    )


def test_a_sentence_whose_voice_has_played_is_forgotten_when_the_next_one_starts() -> None:
    assert ends_of_playing(
        Asked(sentences=(FIRST, SECOND), ending=False),
        piece(0, at=10.0),
        Synthesized(ticket=0, at=10.0),
        piece(1, at=20.0),
        Synthesized(ticket=1, at=20.0),
    ) == [21.0]


UNANSWERED = new_conversation(
    voice_ready=True, unanswered=("Claude is not answering.",), unanswered_after=10.0, settle=0.0, hold_music_delay=0.0
)


def unanswered_history(*events: Event) -> History:
    return reduce(advance, events, (UNANSWERED, ()))


def test_the_wait_for_an_answer_takes_the_ticket_after_the_hold_music() -> None:
    assert unanswered_history(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
    )[1][-1] == (AwaitAnswer(ticket=2, after=10.0))


def test_words_said_after_a_wait_for_an_answer_take_the_next_ticket() -> None:
    assert unanswered_history(
        plain_words("Where are we?", at=LATER),
        SilenceLasted(ticket=0, at=2.0),
        plain_words("And the logs.", at=LATER),
    )[1][-1] == AwaitSilence(ticket=3, until=None, lasting=0.0)


def test_a_claude_code_that_never_answered_is_no_longer_working() -> None:
    assert (
        unanswered_history(
            plain_words("Where are we?", at=LATER),
            SilenceLasted(ticket=0, at=2.0),
            AnswerLasted(ticket=2),
        )[0].working
        is False
    )


def test_a_voice_coming_after_a_lost_one_is_no_longer_lost() -> None:
    assert (
        state_after(
            Asked(sentences=(FIRST, SECOND), ending=False), SynthesisFailed(ticket=0), piece(1, at=10.0)
        ).voice_lost
        is False
    )


def test_noise_after_an_interruption_leaves_the_bridge_no_longer_hearing() -> None:
    assert (
        state_after(
            Asked(sentences=(FIRST,), ending=False),
            *HEARD,
            VoiceDetected(at=1.0),
            Transcribed(
                ordered=None, text="Thank you.", at=LATER, noise=True, stops=False, answered=False, approving=False
            ),
        ).hearing
        is False
    )


def test_speaking_after_a_word_of_approval_cuts_a_voice_still_arriving() -> None:
    assert StopPlaying(heard_at=LATER) in last_commands(
        Asked(sentences=(FIRST,), ending=False),
        piece(0, at=0.0),
        Transcribed(ordered=None, text="Yes.", at=0.5, approving=True, noise=False, stops=False, answered=False),
        VoiceDetected(at=LATER),
    )


def test_a_conversation_starts_silent_idle_and_with_the_rules_it_is_given() -> None:
    assert new_conversation(
        voice_ready=True,
        settle=1.25,
        hold_music_delay=2.0,
        unanswered=("Claude is not answering.",),
        unanswered_after=10.0,
    ) == Conversation(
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
        settle=1.25,
        hold_music_delay=2.0,
        unanswered=("Claude is not answering.",),
        unanswered_after=10.0,
        interjected_until=0.0,
        notifications=(),
        next_notification=0,
        rebuilt=False,
        ordering=False,
        held_since=None,
        voice_ready=True,
        loading=False,
    )


def test_a_reply_after_a_cut_clip_plays_from_the_cut() -> None:
    assert Spoken(sentence=FIRST, at=6.5) in last_commands(
        plain_words("Where are we?", at=5.0),
        SilenceLasted(ticket=0, at=5.0),
        Interjected(duration=2.0, at=5.0),
        CutAsked(at=6.0),
        Asked(sentences=(FIRST,), ending=False),
        Voiced(ticket=0, pcm=SOUND, duration=1.0, at=6.5),
    )


def voiced_notifications(commands: tuple[Command, ...]) -> list[int]:
    return [command.ticket for command in commands if isinstance(command, VoiceNotification)]


def test_notifications_asked_one_after_the_other_get_tickets_that_follow() -> None:
    assert voiced_notifications(
        commands_of(
            NotificationAsked(sentence=FIRST, kind="timer", expires_after=60.0),
            NotificationAsked(sentence=SECOND, kind="task", expires_after=600.0),
        )
    ) == [0, 1]


def test_a_cut_during_a_goodbye_leaves_the_conversation_no_longer_ending() -> None:
    assert state_after(Asked(sentences=(FIRST,), ending=True), CutAsked(at=1.0)).ending is False
