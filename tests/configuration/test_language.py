from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest
from pydantic import ValidationError

from aican.configuration.language import (
    AcknowledgementRoute,
    PhrasingWording,
    language_pack,
    load_instructions,
    parse_language_pack,
)
from aican.configuration.settings import Language, UnderstandingSettings

LANGUAGES: Final[tuple[Language, ...]] = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")
ANNOUNCED_COUNTS: Final = 9
TOOLS_AFTER_A_STOP: Final = frozenset({"reply", "TaskStop", "ToolSearch", "SubagentHandback"})


type RouteOf = Callable[[Language, str], str]


def test_english_is_coded_as_english() -> None:
    assert language_pack("en").code == "en"


def test_english_greets_in_english() -> None:
    assert "I'm listening." in language_pack("en").greetings


def test_english_describes_the_board_tool_in_english() -> None:
    assert language_pack("en").board_tool_description.startswith("Read the board")


def test_english_describes_the_play_tool_in_english() -> None:
    assert language_pack("en").play_tool_description.startswith("Play an audio file")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_where_clips_must_be(language: Language) -> None:
    assert "{directories}" in language_pack(language).play_path_description


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_to_play_audio_files_with_the_play_tool(language: Language) -> None:
    assert " play " in language_pack(language).instructions


def tools_named(text: str) -> frozenset[str]:
    return frozenset(tool for tool in TOOLS_AFTER_A_STOP if tool in text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_stop_in_its_instructions(language: Language) -> None:
    assert tools_named(language_pack(language).instructions) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_stop_when_it_refuses_one(language: Language) -> None:
    assert tools_named(language_pack(language).stop_refusal) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_cut_while_talking(language: Language) -> None:
    assert tools_named(language_pack(language).local_control.cut_while_talking) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_tools_left_after_a_cut_while_silent(language: Language) -> None:
    assert tools_named(language_pack(language).local_control.cut_while_silent) == TOOLS_AFTER_A_STOP


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_claude_the_users_tools_stay_usable_after_a_stop(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).instructions


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_when_it_refuses_one_after_a_stop(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).stop_refusal


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_after_a_cut_while_talking(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).local_control.cut_while_talking


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_users_tools_after_a_cut_while_silent(language: Language) -> None:
    assert "mcp__tool-" in language_pack(language).local_control.cut_while_silent


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_stops_and_quits_a_tool_it_names(language: Language) -> None:
    orders = language_pack(language).orders
    assert [sentence for sentence in (*orders["stop"], *orders["quit"]) if "{name}" not in sentence] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_tells_the_assistant_what_a_failed_order_means(language: Language) -> None:
    assert "order_failed" in language_pack(language).instructions


def test_english_says_that_claude_code_does_not_answer_in_english() -> None:
    assert language_pack("en").unanswered.startswith("Claude is not answering")


def test_english_warns_that_the_voice_is_lost_in_english() -> None:
    assert language_pack("en").voice_lost.startswith("I have lost my voice")


def test_english_says_that_the_speech_synthesizer_is_starting_in_english() -> None:
    assert language_pack("en").voice_starting == "Starting the speech synthesizer."


def test_english_says_that_it_is_ready_to_start_in_english() -> None:
    assert language_pack("en").voice_ready == "Ready to start."


def test_english_tells_the_assistant_a_cut_is_not_the_user_s_words_in_english() -> None:
    assert language_pack("en").local_control.cut_while_talking.startswith("Not the user's words")


def test_english_tells_the_assistant_the_user_missed_the_end_of_its_reply_after_a_cut() -> None:
    assert "did not hear the end of your reply" in language_pack("en").local_control.cut_while_talking


def test_english_tells_the_assistant_a_cut_came_while_the_bridge_was_silent() -> None:
    assert "while it was silent" in language_pack("en").local_control.cut_while_silent


def test_english_tells_the_assistant_not_to_repeat_a_notification_said() -> None:
    assert "Do not repeat it" in language_pack("en").local_control.notification_said


def test_english_asks_the_assistant_to_tell_the_user_of_a_notification_never_said() -> None:
    assert "tell the user briefly" in language_pack("en").local_control.notification_missed


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_names_the_kind_of_a_notification_said_and_missed(language: Language) -> None:
    wording = language_pack(language).local_control
    assert ("{kind}" in wording.notification_said, "{kind}" in wording.notification_missed) == (True, True)


def test_english_describes_the_end_of_session_tool_in_english() -> None:
    assert language_pack("en").end_tool_description.startswith("Say goodbye")


def test_english_asks_the_main_agent_to_delegate_in_english() -> None:
    assert "background agent" in language_pack("en").delegation_refusal


def test_english_instructions_ask_to_hand_work_to_a_background_agent() -> None:
    assert "to a background agent" in language_pack("en").instructions


def test_default_instructions_are_written_in_the_language() -> None:
    assert "in English" in language_pack("en").instructions


def test_instructions_come_from_the_user_file_when_it_exists(tmp_path: Path) -> None:
    path = tmp_path / "instructions.md"
    _ = path.write_text("  Speak like a pirate.\n", encoding="utf-8")
    assert load_instructions(path, default="Be brief.") == "Speak like a pirate."


def test_instructions_fall_back_to_the_default_without_a_user_file(tmp_path: Path) -> None:
    assert load_instructions(tmp_path / "absent.md", default="Be brief.") == "Be brief."


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop, can you stop?", "stop"),
        ("Can you hear me?", "presence"),
        ("Could you check the logs?", "request"),
        ("There is a glitch.", "problem"),
        ("Thanks.", "thanks"),
        ("Goodbye.", "end"),
        ("You did a really good job.", "compliment"),
        ("Yes, that's fine as it is.", "yes"),
        ("Yes, go on, do it.", "go_ahead"),
        ("I just had an idea…", "idea_coming"),
        ("Thank you so much for that.", "thanks"),
        ("I restarted the app.", "presence"),
        ("Let's stop here for today.", "end"),
        ("Nice work, really.", "compliment"),
        ("Great job, thanks.", "compliment"),
        ("Thanks for the help.", "thanks"),
        ("Go ahead, you can launch it.", "go_ahead"),
        ("Off you go.", "go_ahead"),
        ("Yes, that suits me.", "yes"),
        ("Exactly.", "yes"),
        ("Hang on, something just came to me.", "idea_coming"),
        ("We could try another tool.", "idea"),
        ("Okay, it's restarted.", "presence"),
        ("Let's stop here for now.", "end"),
        ("Let's stop here.", "end"),
        ("Hey, can you stop there?", "stop"),
        ("Okay, leave it, stop searching.", "stop"),
        ("No.", "no"),
        ("So, what's next?", "question"),
    ],
)
def test_english_words_take_the_route_of_their_meaning(
    words: str, expected: str, route_of: Callable[[Language, str], str]
) -> None:
    assert route_of("en", words) == expected


@pytest.mark.parametrize(
    "words",
    [
        "I didn't say stop, you went too fast.",
        "Yes, it stopped properly.",
        "Did you have time to read the article or did you stop before?",
        "Okay, let's start with the stop.",
        "Let's leave it like that.",
        "Let's leave it.",
        "Let's stop here.",
        "No, let's leave it as it is.",
    ],
)
def test_english_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("en", words) != "stop"


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop VLC.", "neutral"),
        ("You can stop it, that's fine.", "yes"),
    ],
)
def test_english_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("en", words) == expected


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_route_has_enough_examples(language: Language) -> None:
    assert min(len(route.examples) for route in language_pack(language).acknowledgements) >= 15


def route_names(language: Language) -> list[str]:
    return [route.name for route in language_pack(language).acknowledgements]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_routes_of_french(language: Language) -> None:
    assert route_names(language) == route_names("fr")


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_stop_route_stops(language: Language) -> None:
    stopping = {route.name for route in language_pack(language).acknowledgements if route.stops}
    assert stopping == {"stop"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_presence_route_greets(language: Language) -> None:
    greeting = {route.name for route in language_pack(language).acknowledgements if route.greets}
    assert greeting == {"presence"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_presence_thanks_and_compliments_are_answered_by_their_acknowledgement(language: Language) -> None:
    answered = {route.name for route in language_pack(language).acknowledgements if route.answers}
    assert answered == {"presence", "thanks", "compliment"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_stop_needs_a_close_match(language: Language) -> None:
    stop = next(route for route in language_pack(language).acknowledgements if route.name == "stop")
    assert stop.threshold is not None
    assert stop.threshold > UnderstandingSettings().threshold


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["presence", "end"])
def test_a_presence_or_an_end_of_session_needs_a_closer_match_than_other_routes(language: Language, name: str) -> None:
    route = next(route for route in language_pack(language).acknowledgements if route.name == name)
    assert route.threshold is not None
    assert route.threshold > UnderstandingSettings().threshold


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_route_has_acknowledgements(language: Language) -> None:
    assert all(route.sentences for route in language_pack(language).acknowledgements)


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_acknowledgement_is_one_voxtral_derails_on(language: Language) -> None:
    pack = language_pack(language)
    sentences = {sentence for route in pack.acknowledgements for sentence in route.sentences}
    neutral = {*pack.neutral_acknowledgements, *pack.neutral_question_acknowledgements}
    assert not (sentences | neutral) & {"Top.", "OK.", "Ok."}


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_neutral_acknowledgements_for_a_question(language: Language) -> None:
    assert language_pack(language).neutral_question_acknowledgements


MINIMAL_PACK = """
code = "en"
voice = "neutral_female"
stop_refusal = "Stopped."
delegation_refusal = "Delegate."
unanswered = "Claude is not answering."
voice_lost = "No voice."
voice_starting = "Starting."
voice_ready = "Ready."
reply_tool_description = "Speak"
reply_text_description = "Text"
end_tool_description = "End"
end_text_description = "Goodbye"
board_tool_description = "Board"
play_tool_description = "Play"
play_path_description = "Path in {directory}"
play_label_description = "Label"
hallucinations = ["", "you"]
hallucination_prefixes = ["subtitles by"]
approvals = ["yes", "mm-hmm"]
neutral_acknowledgements = ["Okay."]
neutral_question_acknowledgements = ["Let me see."]

[orders]
stop = ["stop {name}"]
quit = ["quit {name}"]

[announcements]
at_work = ["Two at work."]
many_at_work = "Many at work."

[local_control]
cut_while_talking = "Cut while talking."
cut_while_silent = "Cut while silent."
notification_said = "Said a {kind}."
notification_missed = "Missed a {kind}."

[[acknowledgements]]
name = "yes"
examples = ["Yes."]
sentences = ["Good."]

[[acknowledgements]]
name = "presence"
greets = true
examples = ["Are you there?"]
sentences = ["I'm here.", "I hear you."]
"""


def test_a_language_file_gives_its_pack_with_the_instructions() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="Be brief.").instructions == "Be brief."


def test_a_route_of_a_language_file_needs_no_threshold_and_neither_stops_nor_greets_nor_answers() -> None:
    route = parse_language_pack(MINIMAL_PACK, instructions="").acknowledgements[0]
    assert route == AcknowledgementRoute(name="yes", examples=("Yes.",), sentences=("Good.",))


def test_a_language_greets_with_the_sentences_of_the_route_that_greets() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").greetings == ("I'm here.", "I hear you.")


def test_the_hallucinations_of_a_language_file_are_a_set() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").hallucinations == frozenset({"", "you"})


def test_the_words_of_approval_of_a_language_file_are_a_set() -> None:
    assert parse_language_pack(MINIMAL_PACK, instructions="").approvals == frozenset({"yes", "mm-hmm"})


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_lists_its_words_of_approval(language: Language) -> None:
    assert language_pack(language).approvals


def stops_among_approvals(language: Language, route_of: RouteOf) -> list[str]:
    return [word for word in language_pack(language).approvals if route_of(language, word) == "stop"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_word_of_approval_of_a_language_is_a_stop(language: Language, route_of: RouteOf) -> None:
    assert stops_among_approvals(language, route_of) == []


def test_a_language_file_with_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(
            MINIMAL_PACK.replace('voice = "neutral_female"', 'voice = "neutral_female"\nvoise = "en_female"'),
            instructions="",
        )


def test_a_language_file_missing_a_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('voice = "neutral_female"', ""), instructions="")


def test_a_route_with_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('name = "yes"', 'name = "yes"\nstop = true'), instructions="")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_announces_two_to_ten_tasks_at_work(language: Language) -> None:
    assert len(language_pack(language).announcements.at_work) == ANNOUNCED_COUNTS


def every_announcement(language: Language) -> list[str]:
    announcements = language_pack(language).announcements
    return [*announcements.at_work, announcements.many_at_work]


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_announcement_of_a_language_is_its_own_sentence(language: Language) -> None:
    sentences = every_announcement(language)
    assert len(set(sentences)) == len(sentences)


def test_a_language_file_without_announcements_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = parse_language_pack(MINIMAL_PACK.replace('many_at_work = "Many at work."', ""), instructions="")


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_is_coded_as_its_iso_639_1_code(language: Language) -> None:
    assert language_pack(language).code == language


def test_a_language_without_phrasing_leaves_the_acknowledgements_to_the_router() -> None:
    assert language_pack("en").phrasing is None


def test_a_forbidden_pattern_that_is_no_regular_expression_is_refused() -> None:
    with pytest.raises(ValidationError, match="not a regular expression"):
        _ = PhrasingWording(prompt="Acknowledge.", warm_up="Hello.", forbidden=("(unclosed",))
