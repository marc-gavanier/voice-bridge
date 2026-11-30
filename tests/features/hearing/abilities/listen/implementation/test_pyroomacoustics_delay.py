import numpy as np
import pytest

from voice_bridge.features.hearing.abilities.listen.implementation.pyroomacoustics_delay import PyroomacousticsDelay

RATE = 48000
ESTIMATOR = PyroomacousticsDelay(rate=RATE)


def noise(seconds: float) -> np.ndarray[tuple[int], np.dtype[np.int16]]:
    return np.random.default_rng(7).integers(-8000, 8000, round(seconds * RATE)).astype(np.int16)


def echoed(delay: float) -> tuple[bytes, bytes]:
    played = noise(3.0)
    late = round(delay * RATE)
    heard = played[2 * RATE - late : 3 * RATE - late] // 4
    return heard.tobytes(), played.tobytes()


def test_the_echo_is_found_the_delay_after_what_was_played() -> None:
    estimate = ESTIMATOR(*echoed(0.84))
    assert estimate is not None
    assert estimate.delay == pytest.approx(0.84, abs=0.002)


def test_an_echo_found_is_strong() -> None:
    estimate = ESTIMATOR(*echoed(0.84))
    assert estimate is not None
    assert estimate.strength > 0.3


def test_unrelated_sounds_give_a_weak_estimate() -> None:
    played = noise(3.0).tobytes()
    heard = np.random.default_rng(11).integers(-8000, 8000, RATE).astype(np.int16).tobytes()
    estimate = ESTIMATOR(heard, played)
    assert estimate is not None
    assert estimate.strength < 0.1


def test_nothing_is_estimated_when_nothing_was_played() -> None:
    assert ESTIMATOR(noise(1.0).tobytes(), bytes(3 * RATE * 2)) is None


def test_nothing_is_estimated_when_nothing_was_heard() -> None:
    assert ESTIMATOR(bytes(RATE * 2), noise(3.0).tobytes()) is None
