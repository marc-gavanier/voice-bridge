import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Mapping

    from voice_bridge.features.control.abilities.serve_tools.domain.calls import Launch

GIO: Final = "gio"


def gio_argv(program: str, launch: Launch) -> list[str]:
    return [program, "launch", launch.action.entry, *launch.targets]


@dataclass(frozen=True, slots=True, kw_only=True)
class GioLaunch:
    timeout: float
    environment: Mapping[str, str]
    program: str = GIO

    async def launch(self, launch: Launch, /) -> Outcome:
        with tempfile.TemporaryFile() as errors:
            try:
                with anyio.fail_after(self.timeout):
                    ended = await anyio.run_process(
                        gio_argv(self.program, launch),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=errors,
                        check=False,
                        start_new_session=True,
                        env={**os.environ, **self.environment},
                    )
            except TimeoutError:
                return Failed(reason="gio did not answer in time")
            except OSError as error:
                return Failed(reason=f"gio cannot be run: {error}")
            if ended.returncode != 0:
                _ = errors.seek(0)
                said = errors.read().decode(errors="replace").strip()
                return Failed(reason=said or f"gio launch ended with code {ended.returncode}")
        return Done(value=None)
