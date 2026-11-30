from voice_bridge.features.conversation.abilities.hold_conversation.domain.news import NewsWording, told
from voice_bridge.features.conversation.domain.turn_taking import BridgeCut

WORDING = NewsWording(cut_while_talking="Cut while talking.", cut_while_silent="Cut while silent.")


def test_a_cut_while_the_assistant_talked_is_told_as_such() -> None:
    assert told(BridgeCut(talking=True), WORDING) == "Cut while talking."


def test_a_cut_while_the_bridge_was_silent_is_told_as_such() -> None:
    assert told(BridgeCut(talking=False), WORDING) == "Cut while silent."
