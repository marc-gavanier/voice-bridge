import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from voice_bridge.features.control.abilities.serve_tools.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Mapping

    from voice_bridge.features.control.abilities.serve_tools.domain.calls import Start

SETSID: Final = "setsid"


def setsid_argv(program: str, start: Start) -> list[str]:
    return [program, "--fork", *start.action.argv, *start.targets]


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramStart:
    timeout: float
    environment: Mapping[str, str]
    program: str = SETSID

    async def start(self, start: Start, /) -> Outcome:
        launched = start.action.argv[0]
        if shutil.which(launched) is None:
            return Failed(reason=f"{launched} is not installed")
        try:
            with anyio.fail_after(self.timeout):
                ended = await anyio.run_process(
                    setsid_argv(self.program, start),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    env={**os.environ, **self.environment},
                )
        except TimeoutError:
            return Failed(reason="setsid did not answer in time")
        except OSError as error:
            return Failed(reason=f"setsid cannot be run: {error}")
        if ended.returncode != 0:
            return Failed(reason=f"setsid ended with code {ended.returncode}")
        return Done(value=None)
