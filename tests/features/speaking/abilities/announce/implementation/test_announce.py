import pytest

from aican.features.speaking.abilities.announce.domain.ports import Voice
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import (
    Announcements,
    record_announcements,
)

SOUND = b"\x01\x00" * 480
WORDING = Wording(
    at_work=("Two at work.",),
    many_at_work="Silent many at work.",
    voice_lost="The voice is lost.",
    voice_starting="The voice is starting.",
)


async def voiced(sentence: str) -> bytes | None:
    return None if sentence.startswith("Silent") else SOUND


async def recorded() -> Announcements:
    announcements = Announcements(wording=WORDING)
    voice: Voice = voiced
    await record_announcements(announcements, voice)
    return announcements


def test_no_warning_that_the_voice_is_lost_is_ready_before_it_is_recorded() -> None:
    assert Announcements(wording=WORDING).voice_lost() is None


@pytest.mark.anyio
async def test_a_recorded_warning_that_the_voice_is_lost_gives_its_sentence_and_voice() -> None:
    announcements = await recorded()
    assert announcements.voice_lost() == ("The voice is lost.", SOUND)


def test_no_notice_that_the_voice_is_starting_is_ready_before_it_is_recorded() -> None:
    assert Announcements(wording=WORDING).voice_starting() is None


@pytest.mark.anyio
async def test_a_recorded_notice_that_the_voice_is_starting_gives_its_sentence_and_voice() -> None:
    announcements = await recorded()
    assert announcements.voice_starting() == ("The voice is starting.", SOUND)


def test_no_announcement_is_ready_before_it_is_recorded() -> None:
    assert Announcements(wording=WORDING)(2) is None


@pytest.mark.anyio
async def test_a_recorded_announcement_gives_its_sentence_and_voice() -> None:
    announcements = await recorded()
    assert announcements(2) == ("Two at work.", SOUND)


@pytest.mark.anyio
async def test_a_single_agent_at_work_has_no_announcement() -> None:
    announcements = await recorded()
    assert announcements(1) is None


@pytest.mark.anyio
async def test_an_announcement_without_voice_is_not_played() -> None:
    announcements = await recorded()
    assert announcements(3) is None


@pytest.mark.anyio
async def test_the_number_of_announcements_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await recorded()
    assert "3 announcements ready" in caplog.text
