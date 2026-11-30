import logging
from typing import TYPE_CHECKING, assert_never

import anyio

from voice_bridge.configuration.reload import Loaded, Reloaded, Unreadable, read_settings, reloaded, taken

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable, Mapping
    from pathlib import Path

    from voice_bridge.configuration.settings import Settings

logger = logging.getLogger(__name__)


def _log(reload: Reloaded) -> None:
    if reload.applied:
        logger.info("settings reloaded: applied %s", ", ".join(reload.applied))
    if reload.refused:
        logger.warning("settings reloaded: %s refused, the running values are kept", ", ".join(reload.refused))
    if reload.restart:
        logger.warning("settings reloaded: a restart is needed for %s", ", ".join(reload.restart))
    for each in reload.overridden:
        logger.warning(
            "settings reloaded: %s is set by %s, which wins over the file and keeps it until a restart",
            each.key,
            each.variable,
        )
    if not (reload.applied or reload.refused or reload.restart or reload.overridden):
        logger.info("settings reloaded: nothing changed")


async def _retuned(reload: Reloaded, running: Loaded, retune: Callable[[Settings], Awaitable[Settings]]) -> Reloaded:
    if not reload.applied:
        return reload
    return taken(reload, running=running.settings, settings=await retune(reload.settings))


async def _reload(
    config_file: Path, running: Loaded, environ: Mapping[str, str], retune: Callable[[Settings], Awaitable[Settings]]
) -> Loaded:
    logger.info("reloading the settings from %s", config_file)
    read = await anyio.to_thread.run_sync(read_settings, config_file)
    match read:
        case Unreadable(reason=reason):
            logger.warning("settings not reloaded, the running ones are kept: %s", reason)
            return running
        case Loaded():
            reload = await _retuned(reloaded(running=running, loaded=read, environ=environ), running, retune)
            _log(reload)
            return Loaded(settings=reload.settings, file=reload.file)
        case _:
            assert_never(read)


async def reload_on(
    hangups: AsyncIterable[object],
    config_file: Path,
    running: Loaded,
    environ: Mapping[str, str],
    retune: Callable[[Settings], Awaitable[Settings]],
) -> None:
    current = running
    async for _ in hangups:
        current = await _reload(config_file, current, environ, retune)
