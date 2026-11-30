import logging
from typing import TYPE_CHECKING, assert_never

import anyio

from voice_bridge.configuration.reload import Loaded, Reloaded, Unreadable, read_settings, reloaded

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable, Mapping
    from pathlib import Path

    from voice_bridge.configuration.settings import Settings

logger = logging.getLogger(__name__)


def _log(reload: Reloaded) -> None:
    if reload.applied:
        logger.info("settings reloaded: applied %s", ", ".join(reload.applied))
    if reload.restart:
        logger.warning("settings reloaded: a restart is needed for %s", ", ".join(reload.restart))
    for each in reload.overridden:
        logger.warning(
            "settings reloaded: %s is set by %s, which wins over the file and keeps it until a restart",
            each.key,
            each.variable,
        )
    if not (reload.applied or reload.restart or reload.overridden):
        logger.info("settings reloaded: nothing changed")


async def _reload(
    config_file: Path, running: Loaded, environ: Mapping[str, str], retune: Callable[[Settings], Awaitable[None]]
) -> Loaded:
    logger.info("reloading the settings from %s", config_file)
    read = await anyio.to_thread.run_sync(read_settings, config_file)
    match read:
        case Unreadable(reason=reason):
            logger.warning("settings not reloaded, the running ones are kept: %s", reason)
            return running
        case Loaded():
            reload = reloaded(running=running, loaded=read, environ=environ)
            _log(reload)
            if reload.applied:
                await retune(reload.settings)
            return Loaded(settings=reload.settings, file=reload.file)
        case _:
            assert_never(read)


async def reload_on(
    hangups: AsyncIterable[object],
    config_file: Path,
    running: Loaded,
    environ: Mapping[str, str],
    retune: Callable[[Settings], Awaitable[None]],
) -> None:
    current = running
    async for _ in hangups:
        current = await _reload(config_file, current, environ, retune)
