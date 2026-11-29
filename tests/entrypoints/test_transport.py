from pathlib import Path

from pydantic import SecretStr
from pymumble_rev import User

from voice_bridge.configuration.settings import MumbleSettings, MumbleTransportSettings
from voice_bridge.entrypoints.transport import Role, build_transport, mumble_access
from voice_bridge.features.transport.abilities.carry.domain.ports import Transport
from voice_bridge.features.transport.abilities.carry.implementation.mumble import Mumble
from voice_bridge.features.transport.abilities.carry.implementation.mumble_connection import Access

SPEAKER_HASH = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"

MUMBLE = MumbleSettings(
    host="voice.example.org",
    port=64739,
    password=SecretStr("secret"),
    username="claude",
    server_certificate=Path("/etc/voice-bridge/server.pem"),
    speaker_certificate_hash=SPEAKER_HASH,
)

SPEAKER = User(session=1, name="marc", cert_hash=SPEAKER_HASH)
STRANGER = User(session=2, name="marc", cert_hash="someone else")
BRIDGE = User(session=3, name="claude")


def unmoving() -> float:
    return 0.0


def mumble_for(role: Role) -> Mumble:
    transport: Transport = build_transport(MumbleTransportSettings(mumble=MUMBLE), role, unmoving)
    assert isinstance(transport, Mumble)
    return transport


def test_mumble_carries_the_voice_when_the_settings_choose_it() -> None:
    assert mumble_for(Role.BRIDGE).rate == 48000


def test_the_transport_keeps_the_time_of_the_clock_it_is_given() -> None:
    assert mumble_for(Role.BRIDGE).clock is unmoving


def test_the_bridge_reaches_the_mumble_server_of_the_settings() -> None:
    assert mumble_access(MUMBLE, Role.BRIDGE) == Access(
        host="voice.example.org",
        port=64739,
        username="claude",
        password=MUMBLE.password.get_secret_value(),
        server_certificate=Path("/etc/voice-bridge/server.pem"),
    )


def test_the_rehearsal_joins_under_a_name_of_its_own() -> None:
    assert mumble_access(MUMBLE, Role.REHEARSAL).username == "rehearsal"


def test_the_recorder_joins_under_a_name_of_its_own() -> None:
    assert mumble_access(MUMBLE, Role.RECORDER).username == "recorder"


def test_the_bridge_listens_to_the_speakers_certificate() -> None:
    assert mumble_for(Role.BRIDGE).listened(SPEAKER)


def test_the_bridge_ignores_another_certificate_under_the_speakers_name() -> None:
    assert not mumble_for(Role.BRIDGE).listened(STRANGER)


def test_the_rehearsal_listens_to_the_speakers_certificate() -> None:
    assert mumble_for(Role.REHEARSAL).listened(SPEAKER)


def test_the_recorder_listens_to_the_bridge() -> None:
    assert mumble_for(Role.RECORDER).listened(BRIDGE)


def test_the_recorder_ignores_the_speaker() -> None:
    assert not mumble_for(Role.RECORDER).listened(SPEAKER)
