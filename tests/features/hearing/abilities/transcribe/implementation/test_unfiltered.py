from voice_bridge.features.hearing.abilities.transcribe.implementation.unfiltered import Unfiltered


def test_words_said_by_the_bridge_are_never_taken_for_its_own() -> None:
    unfiltered = Unfiltered()
    unfiltered.said("Go on.", 1.0)
    assert not unfiltered("Go on.")
