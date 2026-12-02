from functools import partial
from typing import TYPE_CHECKING

from aican.features.transport.abilities.carry.implementation.mumble import Mumble, holds_certificate
from aican.features.transport.abilities.carry.implementation.mumble_connection import Access, stay_connected

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican.configuration.settings import MumbleSettings, TransportSettings
    from aican.features.transport.abilities.carry.domain.ports import Transport


def mumble_access(settings: MumbleSettings) -> Access:
    return Access(
        host=settings.host,
        port=settings.port,
        username=settings.username,
        password=settings.password.get_secret_value(),
        server_certificate=settings.server_certificate,
    )


def build_transport(settings: TransportSettings, clock: Callable[[], float]) -> Transport:
    return Mumble(
        connection=partial(stay_connected, mumble_access(settings.mumble)),
        listened=holds_certificate(settings.mumble.speaker_certificate_hash),
        clock=clock,
    )
