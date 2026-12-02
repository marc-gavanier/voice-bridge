from pathlib import Path

from pydantic import SecretStr
from pymumble_rev import User

from aican.configuration.settings import MumbleSettings, MumbleTransportSettings
from aican.entrypoints.transport import build_transport, mumble_access
from aican.features.transport.abilities.carry.domain.ports import Transport
from aican.features.transport.abilities.carry.implementation.mumble import Mumble
from aican.features.transport.abilities.carry.implementation.mumble_connection import Access

SPEAKER_HASH = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"

MUMBLE = MumbleSettings(
    host="voice.example.org",
    port=64739,
    password=SecretStr("secret"),
    username="claude",
    server_certificate=Path("/etc/aican/server.pem"),
    speaker_certificate_hash=SPEAKER_HASH,
)

SPEAKER = User(session=1, name="marc", cert_hash=SPEAKER_HASH)
STRANGER = User(session=2, name="marc", cert_hash="someone else")


def unmoving() -> float:
    return 0.0


def mumble_for() -> Mumble:
    transport: Transport = build_transport(MumbleTransportSettings(mumble=MUMBLE), unmoving)
    assert isinstance(transport, Mumble)
    return transport


def test_mumble_carries_the_voice_when_the_settings_choose_it() -> None:
    assert mumble_for().rate == 48000


def test_the_transport_keeps_the_time_of_the_clock_it_is_given() -> None:
    assert mumble_for().clock is unmoving


def test_the_bridge_reaches_the_mumble_server_of_the_settings() -> None:
    assert mumble_access(MUMBLE) == Access(
        host="voice.example.org",
        port=64739,
        username="claude",
        password=MUMBLE.password.get_secret_value(),
        server_certificate=Path("/etc/aican/server.pem"),
    )


def test_the_bridge_listens_to_the_speakers_certificate() -> None:
    assert mumble_for().listened(SPEAKER)


def test_the_bridge_ignores_another_certificate_under_the_speakers_name() -> None:
    assert not mumble_for().listened(STRANGER)
