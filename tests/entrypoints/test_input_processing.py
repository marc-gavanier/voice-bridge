from dataclasses import dataclass, field

import anyio
import pytest

from voice_bridge.configuration.settings import (
    DelayFollowingSettings,
    InputProcessingSettings,
    LiveKitInputProcessingSettings,
    LiveKitSettings,
    NoInputProcessingSettings,
)
from voice_bridge.entrypoints.input_processing import Processed, Unprocessed, chosen_input
from voice_bridge.features.hearing.abilities.listen.domain.echo_delay import Following, started
from voice_bridge.features.hearing.abilities.listen.domain.reference import Alignment
from voice_bridge.features.hearing.abilities.listen.implementation.listen import DelayFollower
from voice_bridge.features.hearing.abilities.listen.implementation.livekit_echo_cancellation import (
    LiveKitEchoCancellation,
)
from voice_bridge.features.speaking.abilities.mix.domain.played import Played
from voice_bridge.features.transport.abilities.carry.domain.received import Frame

pytestmark = pytest.mark.anyio

RATE = 48000
TWENTY_MS = b"\x01\x00" * 960
FRAME = Frame(pcm=TWENTY_MS, at=2.5, frame_number=7, last=False)
PLAYED = Played(pcm=TWENTY_MS, at=2.0)
LIVEKIT = LiveKitInputProcessingSettings(reference_delay=0.45, jitter=0.02, livekit=LiveKitSettings(stream_delay=0.23))


def installed(_name: str) -> object:
    return object()


def missing(_name: str) -> None:
    return None


def without_pyroomacoustics(name: str) -> object:
    return None if name == "pyroomacoustics" else object()


def chosen(settings: InputProcessingSettings) -> Processed | Unprocessed:
    return chosen_input(settings, RATE, installed)


def processed(settings: InputProcessingSettings) -> Processed:
    chosen_one = chosen(settings)
    assert isinstance(chosen_one, Processed)
    return chosen_one


def stage_of(processing: Processed) -> LiveKitEchoCancellation:
    stage = processing.processing.stage
    assert isinstance(stage, LiveKitEchoCancellation)
    return stage


@dataclass
class Received:
    frames: list[Frame] = field(default_factory=list)

    async def __call__(self, frame: Frame) -> None:
        self.frames.append(frame)


@dataclass
class Kept:
    played: list[Played] = field(default_factory=list)

    def __call__(self, played: Played, /) -> None:
        self.played.append(played)


def subtracting(heard: bytes, reference: bytes, /) -> bytes:
    return bytes(a - b for a, b in zip(heard, reference, strict=True))


async def heard_through(processing: Processed | Unprocessed) -> list[Frame]:
    received = Received()
    await processing.heard(received)(FRAME)
    return received.frames


def kept_through(processing: Processed | Unprocessed) -> list[Played]:
    kept = Kept()
    processing.played(kept)(PLAYED)
    return kept.played


def test_nothing_is_plugged_in_when_the_settings_process_nothing() -> None:
    assert chosen(NoInputProcessingSettings()) == Unprocessed()


def test_nothing_is_plugged_in_when_livekit_is_not_installed() -> None:
    assert chosen_input(LIVEKIT, RATE, missing) == Unprocessed()


def test_livekit_cancels_the_echo_at_the_rate_of_the_transport() -> None:
    assert stage_of(processed(LIVEKIT)).rate == RATE


def test_livekit_is_told_the_stream_delay_of_its_settings() -> None:
    assert stage_of(processed(LIVEKIT)).stream_delay == 0.23


def test_the_reference_is_aligned_by_the_settings_at_the_rate_of_the_transport() -> None:
    assert processed(LIVEKIT).processing.alignment == Alignment(rate=RATE, delay=0.45, jitter=0.02, history=3.0)


async def test_a_frame_goes_unprocessed_where_it_is_heard_when_nothing_processes_it() -> None:
    assert await heard_through(Unprocessed()) == [FRAME]


def test_what_is_played_is_still_kept_when_nothing_processes_what_is_heard() -> None:
    assert kept_through(Unprocessed()) == [PLAYED]


def test_retuning_nothing_changes_nothing() -> None:
    unprocessed = Unprocessed()
    unprocessed.retune(LIVEKIT)
    assert unprocessed == Unprocessed()


def test_what_is_played_is_still_kept_when_what_is_heard_is_processed() -> None:
    assert kept_through(processed(LIVEKIT)) == [PLAYED]


async def test_a_frame_heard_goes_through_the_stage_with_what_was_played_the_delay_before() -> None:
    processing = processed(LiveKitInputProcessingSettings(reference_delay=0.5))
    processing.processing.stage = subtracting
    processing.played(Kept())(PLAYED)
    assert [frame.pcm for frame in await heard_through(processing)] == [bytes(len(TWENTY_MS))]


async def test_a_processed_frame_keeps_its_moment_and_number() -> None:
    frame = (await heard_through(processed(LIVEKIT)))[0]
    assert (frame.at, frame.frame_number, frame.last) == (2.5, 7, False)


def test_a_retune_aligns_the_reference_anew() -> None:
    processing = processed(FIXED)
    processing.retune(NoInputProcessingSettings(reference_delay=0.3, jitter=0.0, follow=FIXED.follow))
    assert processing.processing.alignment == Alignment(rate=RATE, delay=0.3, jitter=0.0, history=0.0)


def test_a_retune_tells_livekit_its_new_stream_delay() -> None:
    processing = processed(LIVEKIT)
    processing.retune(LiveKitInputProcessingSettings(livekit=LiveKitSettings(stream_delay=0.1)))
    assert stage_of(processing).stream_delay == 0.1


FIXED = LIVEKIT.model_copy(update={"follow": DelayFollowingSettings(adapter="none")})


def follower_of(processing: Processed) -> DelayFollower:
    assert processing.follower is not None
    return processing.follower


def test_the_delay_of_the_echo_is_followed_from_the_whole_delay_of_the_settings() -> None:
    assert follower_of(processed(LIVEKIT)).state == started(0.68)


def test_the_delay_of_the_echo_is_followed_by_the_rules_of_the_settings() -> None:
    assert follower_of(processed(LIVEKIT)).rules == Following(strength=0.15, agreement=0.05, longest=2.0)


def test_the_reference_leaves_livekit_its_stream_delay_of_the_echo_followed() -> None:
    assert follower_of(processed(LIVEKIT)).lead == 0.23


def test_nothing_follows_the_delay_when_the_settings_keep_it_fixed() -> None:
    assert processed(FIXED).follower is None


def test_a_fixed_delay_keeps_no_history() -> None:
    assert processed(FIXED).processing.alignment.history == 0.0


def test_nothing_follows_the_delay_when_pyroomacoustics_is_not_installed() -> None:
    chosen_one = chosen_input(LIVEKIT, RATE, without_pyroomacoustics)
    assert isinstance(chosen_one, Processed)
    assert chosen_one.follower is None


async def test_following_nothing_returns_at_once() -> None:
    await Unprocessed().follow()
    await processed(FIXED).follow()


async def test_the_follower_estimates_until_cancelled() -> None:
    processing = processed(LIVEKIT)
    with anyio.move_on_after(0.3):
        await processing.follow()
    assert processing.processing.alignment.delay == 0.45


def test_a_retune_gives_the_follower_the_new_stream_delay() -> None:
    processing = processed(LIVEKIT)
    processing.retune(LiveKitInputProcessingSettings(livekit=LiveKitSettings(stream_delay=0.1)))
    assert processing.processing.alignment.delay == pytest.approx(0.58)


def test_a_retune_to_another_adapter_keeps_livekits_stream_delay() -> None:
    processing = processed(LIVEKIT)
    processing.retune(NoInputProcessingSettings())
    assert processing.processing.alignment.delay == pytest.approx(0.45)
