import sys
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from anyio.abc import TaskGroup

from voice_bridge.configuration.language import PhrasingWording
from voice_bridge.configuration.settings import (
    ClaudeCodeAcknowledgementSettings,
    ClaudeCodePhrasingSettings,
    RouterAcknowledgementSettings,
)
from voice_bridge.entrypoints.acknowledgement import (
    GRACE,
    Acknowledging,
    PhrasingWiring,
    SwitchedAcknowledgement,
    chosen,
    claude_code_setup,
    switch_acknowledgement,
)
from voice_bridge.features.conversation.domain.turn_trace import AcknowledgementChosen, Report
from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseOutcome
from voice_bridge.features.speaking.abilities.acknowledge.implementation.acknowledge import Clips
from voice_bridge.features.speaking.abilities.acknowledge.implementation.claude_code import ClaudeCode, ClaudeCodeSetup

pytestmark = pytest.mark.anyio

PATIENCE: Final = 10.0
SOUND: Final = b"\x01\x00" * 480
WORDING: Final = PhrasingWording(prompt="Acknowledge.", warm_up="Hello.", forbidden=(r"\bI will\b",))
FAKE: Final = """
import json, sys
for line in sys.stdin:
    print(json.dumps({"type": "system", "subtype": "init", "apiKeySource": "none"}), flush=True)
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Go on."}), flush=True)
"""


def first(sentences: Sequence[str]) -> str:
    return sentences[0]


def fake_claude(directory: Path) -> str:
    path = directory / "claude"
    _ = path.write_text(f"#!{sys.executable}\n{FAKE}", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def claude_code_settings(directory: Path) -> ClaudeCodeAcknowledgementSettings:
    return ClaudeCodeAcknowledgementSettings(
        wait=PATIENCE, claude_code=ClaudeCodePhrasingSettings(executable=fake_claude(directory))
    )


async def voiced(sentence: str) -> bytes | None:
    return SOUND if sentence else None


def stop_route(words: str) -> str | None:
    return "stop" if words.startswith("Stop") else None


async def clips() -> Clips:
    recorded = Clips(draw=first)
    recorded.pools = [{"Let me see.": SOUND}]
    return recorded


@dataclass(slots=True)
class Wired:
    reports: list[Report] = field(default_factory=list)

    def wiring(self, wording: PhrasingWording | None = WORDING) -> PhrasingWiring:
        return PhrasingWiring(
            voice=voiced,
            route_of=stop_route,
            telemetry=self.reports.append,
            wording=wording,
            environment={"PATH": "/usr/bin:/bin"},
        )


async def warm(acknowledging: Acknowledging) -> None:
    assert acknowledging.phrased is not None
    phrasing = cast("ClaudeCode", acknowledging.phrased.phrase)
    with anyio.fail_after(PATIENCE):
        while True:
            if phrasing.spares.statistics().tasks_waiting_send > 0:
                return
            await anyio.sleep(0.01)


@asynccontextmanager
async def switching() -> AsyncGenerator[tuple[Acknowledging, TaskGroup]]:
    acknowledging = Acknowledging()
    async with anyio.create_task_group() as tasks:
        yield acknowledging, tasks
        tasks.cancel_scope.cancel()


def test_the_claude_code_setup_takes_the_settings_and_the_wording_of_the_language() -> None:
    assert claude_code_setup(ClaudeCodePhrasingSettings(model="sonnet"), WORDING) == ClaudeCodeSetup(
        executable="claude",
        model="sonnet",
        effort="low",
        prompt="Acknowledge.",
        warm_up="Hello.",
        turns=5,
        timeout=15.0,
        retry=30.0,
        grace=GRACE,
    )


def test_an_outcome_is_reported_as_the_acknowledgement_chosen_at_its_time() -> None:
    outcome = PhraseOutcome(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1
    )
    assert chosen(outcome, 3.0) == AcknowledgementChosen(
        words="Hi?", sentence="Go on.", source="phrased", reason=None, phrasing=0.5, voicing=0.2, waited=0.1, at=3.0
    )


async def test_the_router_says_the_acknowledgement_by_default() -> None:
    acknowledging = Acknowledging()
    acknowledging.anticipate("Where are we?")
    assert await SwitchedAcknowledgement(acknowledging=acknowledging, clips=await clips())("Where are we?") == (
        "Let me see.",
        SOUND,
    )


async def test_claude_code_writes_the_acknowledgement_once_chosen(tmp_path: Path) -> None:
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, claude_code_settings(tmp_path), Wired().wiring(), tasks)
        await warm(acknowledging)
        acknowledging.anticipate("Where are we?")
        said = await SwitchedAcknowledgement(acknowledging=acknowledging, clips=await clips())("Where are we?")
    assert said == ("Go on.", SOUND)


async def test_the_acknowledgement_chosen_is_reported(tmp_path: Path) -> None:
    wired = Wired()
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, claude_code_settings(tmp_path), wired.wiring(), tasks)
        await warm(acknowledging)
        _ = await SwitchedAcknowledgement(acknowledging=acknowledging, clips=await clips())("Where are we?")
    assert [
        (report.source, report.sentence) for report in wired.reports if isinstance(report, AcknowledgementChosen)
    ] == [("phrased", "Go on.")]


async def test_the_words_of_a_routed_route_keep_the_routers_acknowledgement(tmp_path: Path) -> None:
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, claude_code_settings(tmp_path), Wired().wiring(), tasks)
        said = await SwitchedAcknowledgement(acknowledging=acknowledging, clips=await clips())("Stop it.")
    assert said == ("Let me see.", SOUND)


async def test_a_language_without_wording_keeps_the_router(tmp_path: Path) -> None:
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, claude_code_settings(tmp_path), Wired().wiring(None), tasks)
        assert acknowledging.phrased is None


async def test_going_back_to_the_router_closes_claude_code(tmp_path: Path) -> None:
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, claude_code_settings(tmp_path), Wired().wiring(), tasks)
        phrased = acknowledging.phrased
        await switch_acknowledgement(acknowledging, RouterAcknowledgementSettings(), Wired().wiring(), tasks)
        await anyio.wait_all_tasks_blocked()
        assert (acknowledging.phrased, phrased is not None and phrased.closed) == (None, True)


async def test_new_settings_start_a_new_claude_code(tmp_path: Path) -> None:
    settings = claude_code_settings(tmp_path)
    async with switching() as (acknowledging, tasks):
        await switch_acknowledgement(acknowledging, settings, Wired().wiring(), tasks)
        before = acknowledging.phrased
        await switch_acknowledgement(acknowledging, settings.model_copy(update={"wait": 0.1}), Wired().wiring(), tasks)
        assert (acknowledging.phrased is not before, acknowledging.phrased is not None) == (True, True)
