import secrets
import subprocess
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

import anyio
import pytest
from anyio.abc import ByteReceiveStream, Process

PATIENCE: Final = 10.0


def configuration(directory: Path, address: str) -> Path:
    path = directory / "bus.conf"
    parts = (
        "<!DOCTYPE busconfig PUBLIC '-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN'",
        " 'http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd'>",
        f"<busconfig><type>session</type><listen>{address}</listen><auth>EXTERNAL</auth>",
        "<policy context='default'><allow send_destination='*'/><allow receive_sender='*'/><allow own='*'/>",
        "</policy></busconfig>",
    )
    _ = path.write_text("".join(parts), encoding="utf-8")
    return path


@asynccontextmanager
async def running_bus(directory: Path) -> AsyncGenerator[tuple[str, Process]]:
    address = f"unix:abstract=voice-bridge-test-{secrets.token_hex(8)}"
    command = ["dbus-daemon", "--nofork", f"--config-file={configuration(directory, address)}", "--print-address"]
    async with await anyio.open_process(command, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as daemon:
        stdout: ByteReceiveStream | None = daemon.stdout
        assert stdout is not None
        with anyio.fail_after(PATIENCE):
            printed = await stdout.receive()
        yield printed.decode().strip(), daemon
        if daemon.returncode is None:
            daemon.terminate()


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


@pytest.fixture
async def stoppable_bus(tmp_path: Path) -> AsyncIterator[tuple[str, Process]]:
    async with running_bus(tmp_path) as running:
        yield running


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
