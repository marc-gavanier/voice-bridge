import socket
import threading
import wave
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest

from voice_bridge.features.speaking.domain.audio import AudioUnreadable
from voice_bridge.features.speaking.implementation.pyav_decoder import StreamDecoder, decode_audio
from voice_bridge.libraries.audio.pcm import duration

RATE = 48000
DAMAGED = Path(__file__).parents[3] / "fixtures" / "damaged.mp3"


def written(path: Path, rate: int, seconds: float) -> Path:
    samples = (np.sin(np.linspace(0, 440 * 2 * np.pi * seconds, int(rate * seconds))) * 16000).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(np.repeat(samples, 2).tobytes())
    return path


def pcm_of(frame: bytes | AudioUnreadable) -> bytes:
    assert isinstance(frame, bytes)
    return frame


def decoded(path: Path) -> bytes:
    return b"".join(pcm_of(frame) for frame in decode_audio(str(path), RATE))


def last_frame(path: Path) -> bytes | AudioUnreadable:
    return list(decode_audio(str(path), RATE))[-1]


def reason_of(frame: bytes | AudioUnreadable) -> str:
    assert isinstance(frame, AudioUnreadable)
    return frame.reason


def test_a_file_is_decoded_as_mono_pcm_at_the_rate_asked(tmp_path: Path) -> None:
    pcm = decoded(written(tmp_path / "music.wav", 44100, 1.0))
    assert len(pcm) / 2 == pytest.approx(RATE, rel=0.01)


def test_a_file_is_decoded_frame_by_frame(tmp_path: Path) -> None:
    frames = list(decode_audio(str(written(tmp_path / "music.wav", 44100, 1.0)), RATE))
    assert len(frames) > 1


def test_a_missing_file_is_unreadable_only_when_its_first_frame_is_asked(tmp_path: Path) -> None:
    frames = decode_audio(str(tmp_path / "missing.wav"), RATE)
    assert isinstance(next(frames), AudioUnreadable)


def test_a_damaged_frame_is_skipped_and_the_rest_of_the_file_is_decoded() -> None:
    assert duration(decoded(DAMAGED), RATE) > 0.95


def not_audio(path: Path) -> Path:
    _ = path.write_text("not audio", encoding="utf-8")
    return path


def test_a_file_that_is_not_audio_ends_its_frames_as_unreadable(tmp_path: Path) -> None:
    assert isinstance(last_frame(not_audio(tmp_path / "notes.mp3")), AudioUnreadable)


def test_an_unreadable_file_says_what_ffmpeg_found(tmp_path: Path) -> None:
    assert "Invalid data found when processing input" in reason_of(last_frame(not_audio(tmp_path / "notes.mp3")))


def test_a_stream_that_cannot_be_reached_ends_its_frames_as_unreadable() -> None:
    assert isinstance(list(decode_audio("http://127.0.0.1:9/radio.mp3", RATE))[-1], AudioUnreadable)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[str]:
    _ = written(tmp_path / "radio.wav", 44100, 1.0)
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{server.server_address[1]}/radio.wav"
        server.shutdown()


@pytest.fixture
def silent_server() -> Iterator[str]:
    with socket.create_server(("127.0.0.1", 0)) as listening:
        yield f"http://127.0.0.1:{listening.getsockname()[1]}/radio.mp3"


def test_a_stream_is_decoded_as_mono_pcm_at_the_rate_asked(served: str) -> None:
    pcm = b"".join(pcm_of(frame) for frame in StreamDecoder(timeout=5.0)(served, RATE))
    assert len(pcm) / 2 == pytest.approx(RATE, rel=0.01)


def test_a_stream_that_never_answers_ends_as_unreadable_once_its_timeout_has_passed(silent_server: str) -> None:
    assert isinstance(list(StreamDecoder(timeout=0.2)(silent_server, RATE))[-1], AudioUnreadable)


def test_a_stream_that_cannot_be_reached_ends_as_unreadable_too() -> None:
    assert isinstance(list(StreamDecoder(timeout=5.0)("http://127.0.0.1:9/radio.mp3", RATE))[-1], AudioUnreadable)
