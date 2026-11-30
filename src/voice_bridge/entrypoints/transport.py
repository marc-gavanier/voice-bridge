from enum import Enum, auto
from functools import partial
from typing import TYPE_CHECKING, assert_never

from voice_bridge.features.transport.abilities.carry.implementation.mumble import Mumble, holds_certificate
from voice_bridge.features.transport.abilities.carry.implementation.mumble_connection import Access, stay_connected

if TYPE_CHECKING:
    from collections.abc import Callable

    from voice_bridge.configuration.settings import MumbleSettings, TransportSettings
    from voice_bridge.features.transport.abilities.carry.domain.ports import Transport


class Role(Enum):
    BRIDGE = auto()
    REHEARSAL = auto()


def mumble_access(settings: MumbleSettings, role: Role) -> Access:
    match role:
        case Role.BRIDGE:
            username = settings.username
        case Role.REHEARSAL:
            username = "rehearsal"
        case _:
            assert_never(role)
    return Access(
        host=settings.host,
        port=settings.port,
        username=username,
        password=settings.password.get_secret_value(),
        server_certificate=settings.server_certificate,
    )


def build_transport(settings: TransportSettings, role: Role, clock: Callable[[], float]) -> Transport:
    return Mumble(
        connection=partial(stay_connected, mumble_access(settings.mumble, role)),
        listened=holds_certificate(settings.mumble.speaker_certificate_hash),
        clock=clock,
    )
