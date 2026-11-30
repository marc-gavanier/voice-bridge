import anyio
import pytest

from voice_bridge.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    Prompt,
    SessionUpdate,
)
from voice_bridge.features.conversation.abilities.hold_conversation.implementation.echo import Echo

pytestmark = pytest.mark.anyio


async def echoed(prompt: Prompt) -> SessionUpdate:
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](1)
    async with updates_in, updates_out:
        await Echo(updates=updates_in).prompt(prompt)
        return await updates_out.receive()


async def test_the_echo_answers_a_prompt_with_its_own_words() -> None:
    assert await echoed(
        Prompt(text="Hello.", acknowledgement="Let me see.", interrupted=False, failure=None)
    ) == AgentMessageChunk(text="Hello.", recording=None, closing=False)


async def test_the_echo_logs_what_it_repeats(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await echoed(Prompt(text="Wait.", interrupted=True, acknowledgement="All right.", failure=None))
    assert "repeating 'Wait.' after an interruption, acknowledged with 'All right.'" in caplog.text


async def test_closing_the_echo_ends_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](1)
    async with updates_in, updates_out:
        await Echo(updates=updates_in).close()
    assert "the rehearsal has no assistant to end" in caplog.text


async def test_telling_the_echo_only_logs_it(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](1)
    async with updates_in, updates_out:
        await Echo(updates=updates_in).tell("A program cut the bridge off.")
    assert "the rehearsal tells no assistant: 'A program cut the bridge off.'" in caplog.text
