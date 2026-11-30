import math
import wave
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from functools import reduce
from pathlib import Path

import anyio
import pytest

from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import Estimate, Following, started
from voice_bridge.features.hearing.abilities.listen.domain.heard import (
    Heard,
    Speaking,
    Turn,
    TurnChecked,
    Utterance,
    VoiceStarted,
)
from voice_bridge.features.hearing.abilities.listen.domain.ports import VoiceDetector
from voice_bridge.features.hearing.abilities.listen.domain.reference import Alignment
from voice_bridge.features.hearing.abilities.listen.domain.voicing import Voicing
from voice_bridge.features.hearing.abilities.listen.implementation.listen import (
    DelayFollower,
    Ears,
    ProcessedInput,
    Tuning,
    advance,
    listen,
    tuned,
)
from voice_bridge.features.hearing.domain.utterance import NOTHING_HEARD, Dismissed, Listening, UtteranceRules

RATE = 48000
PACKET_BYTES = 1920
SPEECH = Path(__file__).parents[5] / "fixtures" / "speech.wav"
ANY_VOLUME = Voicing(volume_threshold=0.0, probability=0.5)
RULES = UtteranceRules(
    silence=0.8,
    longest=30.0,
    shortest_voice=0.3,
    preroll=0.3,
    barge_in=0.5,
    barge_window=1.0,
    short_pause=None,
    unfinished_silence=None,
)


def scoring(probability: float) -> VoiceDetector:
    return lambda _: probability


@dataclass
class RecordingDetector:
    scored: list[bytes] = field(default_factory=list)

    def __call__(self, pcm: bytes, /) -> float:
        self.scored.append(pcm)
        return 1.0


def ears(detector: VoiceDetector, voicing: Voicing = ANY_VOLUME, turn: Turn | None = None) -> Ears:
    rules = RULES if turn is None else replace(RULES, short_pause=0.2)
    return Ears(detector=detector, voicing=voicing, rules=rules, rate=RATE, turn=turn)


EARS = ears(scoring(1.0))
DEAF_EARS = ears(scoring(0.0))


@dataclass(frozen=True, slots=True, kw_only=True)
class Received:
    pcm: bytes
    at: float


type Tick = tuple[Received | None, float]


def speech_ticks() -> list[Tick]:
    with wave.open(str(SPEECH), "rb") as recording:
        pcm = recording.readframes(recording.getnframes())
    starts = range(0, len(pcm) - PACKET_BYTES + 1, PACKET_BYTES)
    return [
        (Received(pcm=pcm[start : start + PACKET_BYTES], at=index * 0.02), index * 0.02)
        for index, start in enumerate(starts)
    ]


def packet_audio(ticks: list[Tick]) -> list[bytes]:
    return [packet.pcm for packet, _ in ticks if packet is not None]


def silence_ticks(count: int) -> list[Tick]:
    return [(Received(pcm=bytes(PACKET_BYTES), at=index * 0.02), index * 0.02) for index in range(count)]


EARS_TOO_LOUD_TO_REACH = ears(scoring(1.0), Voicing(volume_threshold=1e9, probability=0.5))


def heard(ticks: list[Tick], ears: Ears = EARS) -> tuple[Heard, ...]:
    def step(result: tuple[Listening, tuple[Heard, ...]], tick: Tick) -> tuple[Listening, tuple[Heard, ...]]:
        state, reported = advance(ears, result[0], tick[0], tick[1])
        return state, (*result[1], *reported)

    return reduce(step, ticks, (NOTHING_HEARD, ()))[1]


def test_speech_is_reported_first_as_starting_then_as_speaking() -> None:
    assert [type(each) for each in heard(speech_ticks())[:2]] == [VoiceStarted, Speaking]


def test_speech_starts_only_once_per_utterance() -> None:
    assert sum(isinstance(each, VoiceStarted) for each in heard(speech_ticks())) == 1


def test_speech_followed_by_a_pause_is_an_utterance() -> None:
    assert isinstance(heard([*speech_ticks(), (None, 10.0)])[-1], Utterance)


def test_speech_quieter_than_the_volume_threshold_is_never_reported() -> None:
    assert heard([*speech_ticks(), (None, 10.0)], EARS_TOO_LOUD_TO_REACH) == ()


def test_sound_the_detector_does_not_take_for_voice_is_never_reported() -> None:
    assert heard([*speech_ticks(), (None, 10.0)], DEAF_EARS) == ()


def test_sound_scored_below_the_probability_is_never_reported() -> None:
    assert heard([*speech_ticks(), (None, 10.0)], ears(scoring(0.49))) == ()


def test_the_detector_scores_the_audio_of_each_packet() -> None:
    detector = RecordingDetector()
    _ = heard(speech_ticks(), ears(detector))
    assert detector.scored == packet_audio(speech_ticks())


def test_a_pause_alone_is_never_reported() -> None:
    assert advance(EARS, NOTHING_HEARD, None, 1.0)[1] == ()


async def ticks_of(ticks: list[Tick]) -> AsyncIterator[Received | None]:
    for tick, _ in ticks:
        yield tick


async def listened(*tunings: Tuning, more_to_come: bool) -> list[Heard]:
    sent, received = anyio.create_memory_object_stream[Heard](math.inf)
    tuning, tuned_in = anyio.create_memory_object_stream[Tuning](math.inf)
    async with received, tuned_in:
        async with sent, tuning:
            for each in tunings:
                tuning.send_nowait(each)
            if not more_to_come:
                tuning.close()
            await listen(EARS, ticks_of(speech_ticks()), sent.send, lambda: 0.0, tuned_in)
        return [each async for each in received]


@pytest.mark.anyio
async def test_listening_reports_what_it_hears() -> None:
    assert isinstance((await listened(more_to_come=True))[0], VoiceStarted)


DEAF = Tuning(voicing=Voicing(volume_threshold=math.inf, probability=0.5), rules=RULES, turn_threshold=None)
HEARING = Tuning(voicing=ANY_VOLUME, rules=RULES, turn_threshold=None)


@pytest.mark.anyio
async def test_a_tuning_received_before_a_frame_applies_to_it() -> None:
    assert await listened(DEAF, more_to_come=False) == []


@pytest.mark.anyio
async def test_the_latest_tuning_received_applies() -> None:
    assert isinstance((await listened(DEAF, HEARING, more_to_come=False))[0], VoiceStarted)


LONGER_RULES = replace(RULES, silence=1.2)


def test_a_tuning_sets_the_voicing() -> None:
    assert tuned(EARS, DEAF).voicing == DEAF.voicing


def test_a_tuning_sets_the_rules() -> None:
    assert tuned(EARS, replace(HEARING, rules=LONGER_RULES)).rules == LONGER_RULES


def threshold_of(ears: Ears) -> float:
    assert ears.turn is not None
    return ears.turn.threshold


def test_a_tuning_sets_the_threshold_of_the_turn() -> None:
    assert threshold_of(tuned(ears_judging(0.9), replace(HEARING, turn_threshold=0.8))) == 0.8


def test_a_tuning_without_a_threshold_keeps_the_turn() -> None:
    judging = ears_judging(0.9)
    assert tuned(judging, HEARING).turn == judging.turn


def test_a_tuning_gives_no_turn_to_ears_without_one() -> None:
    assert tuned(EARS, replace(HEARING, turn_threshold=0.8)).turn is None


def test_a_sound_too_short_to_be_an_utterance_is_reported_as_dismissed() -> None:
    assert [type(each) for each in heard([*silence_ticks(5), (None, 10.0)])] == [
        VoiceStarted,
        Dismissed,
    ]


def ears_judging(probability: float) -> Ears:
    return ears(scoring(1.0), turn=Turn(judge=lambda _: probability, threshold=0.5))


def after_a_short_pause(ears: Ears) -> tuple[Heard, ...]:
    return heard([*silence_ticks(50), (None, 1.25)], ears)


def test_a_finished_turn_ends_the_utterance_after_a_short_pause() -> None:
    assert [type(each) for each in after_a_short_pause(ears_judging(0.9))[-2:]] == [TurnChecked, Utterance]


def test_an_unfinished_turn_keeps_listening_after_a_short_pause() -> None:
    assert isinstance(after_a_short_pause(ears_judging(0.1))[-1], TurnChecked)


def last_check(heard_so_far: tuple[Heard, ...]) -> TurnChecked:
    return next(each for each in reversed(heard_so_far) if isinstance(each, TurnChecked))


def test_the_turn_check_reports_the_probability() -> None:
    assert last_check(after_a_short_pause(ears_judging(0.9))).probability == 0.9


def test_the_turn_check_reports_how_long_the_pause_lasted() -> None:
    assert last_check(after_a_short_pause(ears_judging(0.9))).pause == pytest.approx(0.27)


def test_without_a_turn_judge_no_turn_is_checked() -> None:
    assert TurnChecked not in [type(each) for each in after_a_short_pause(EARS)]


TEN_MS = b"\x05\x00" * 480
TWENTY_MS = TEN_MS * 2
ALIGNMENT = Alignment(rate=RATE, delay=0.5, jitter=0.06, history=0.0)


def subtracting(heard: bytes, reference: bytes, /) -> bytes:
    return bytes(a - b for a, b in zip(heard, reference, strict=True))


def processed(alignment: Alignment = ALIGNMENT) -> ProcessedInput:
    return ProcessedInput(stage=subtracting, alignment=alignment)


def test_a_sound_heard_goes_through_the_stage_with_what_was_played_the_delay_before() -> None:
    processing = processed()
    processing.played(Received(pcm=TEN_MS, at=1.0))
    assert processing(Received(pcm=TEN_MS, at=1.5)) == bytes(len(TEN_MS))


def test_a_sound_heard_with_nothing_played_goes_through_the_stage_with_silence() -> None:
    assert processed()(Received(pcm=TEN_MS, at=1.5)) == TEN_MS


def test_the_sounds_heard_follow_each_other_on_the_clock() -> None:
    processing = processed()
    processing.played(Received(pcm=TWENTY_MS, at=1.0))
    _ = processing(Received(pcm=TEN_MS, at=1.5))
    assert processing(Received(pcm=TEN_MS, at=1.5)) == bytes(len(TEN_MS))


def test_a_retuned_delay_applies_to_the_next_sound_heard() -> None:
    processing = processed()
    processing.played(Received(pcm=TEN_MS, at=1.0))
    processing.retune(replace(ALIGNMENT, delay=0.3))
    assert processing(Received(pcm=TEN_MS, at=1.3)) == bytes(len(TEN_MS))


FOLLOWING = Following(strength=0.1, agreement=0.03, longest=2.0)
FOLLOWED_ALIGNMENT = replace(ALIGNMENT, history=3.0)


@dataclass
class Estimating:
    delays: list[float | None]
    asked: list[tuple[int, int]] = field(default_factory=list)

    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None:
        self.asked.append((len(heard), len(played)))
        delay = self.delays.pop(0) if self.delays else None
        return None if delay is None else Estimate(delay=delay, strength=0.5)


def follower(delays: list[float | None]) -> DelayFollower:
    processing = processed(FOLLOWED_ALIGNMENT)
    processing.played(Received(pcm=TEN_MS, at=1.0))
    _ = processing(Received(pcm=TEN_MS, at=1.5))
    return DelayFollower(
        processing=processing,
        estimator=Estimating(list(delays)),
        rules=FOLLOWING,
        window=1.0,
        lead=0.18,
        state=started(0.68),
    )


async def estimated(delays: list[float | None]) -> DelayFollower:
    following = follower(delays)
    for _ in delays:
        await following.estimate()
    return following


@pytest.mark.anyio
async def test_two_agreeing_estimates_move_the_reference_by_the_stages_share() -> None:
    assert (await estimated([0.9, 0.9])).processing.alignment.delay == pytest.approx(0.72)


@pytest.mark.anyio
async def test_a_single_estimate_leaves_the_reference_where_it_was() -> None:
    assert (await estimated([0.9])).processing.alignment.delay == pytest.approx(0.5)


@pytest.mark.anyio
async def test_nothing_estimated_leaves_the_reference_where_it_was() -> None:
    assert (await estimated([None, None])).processing.alignment.delay == pytest.approx(0.5)


@pytest.mark.anyio
async def test_the_estimator_gets_the_window_heard_and_the_longest_delay_before_it_played() -> None:
    following = await estimated([None])
    assert following.estimator == Estimating([], asked=[(96000, 288000)])


@pytest.mark.anyio
async def test_nothing_is_estimated_before_anything_is_heard() -> None:
    following = DelayFollower(
        processing=processed(FOLLOWED_ALIGNMENT),
        estimator=Estimating([0.9]),
        rules=FOLLOWING,
        window=1.0,
        lead=0.18,
        state=started(0.68),
    )
    await following.estimate()
    assert following.estimator == Estimating([0.9])


@pytest.mark.anyio
async def test_a_follower_estimates_again_and_again() -> None:
    following = follower([0.9, 0.9, None])
    with anyio.move_on_after(0.05):
        await following.follow(0.01)
    assert following.processing.alignment.delay == pytest.approx(0.72)


def test_a_retuned_follower_keeps_the_echo_it_followed_with_the_new_share_of_the_stage() -> None:
    following = follower([])
    following.retune(rules=FOLLOWING, window=1.0, lead=0.08, alignment=replace(FOLLOWED_ALIGNMENT, delay=0.1))
    assert following.processing.alignment.delay == pytest.approx(0.6)
