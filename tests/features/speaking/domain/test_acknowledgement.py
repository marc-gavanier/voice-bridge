from voice_bridge.features.speaking.domain.acknowledgement import fresh


def test_the_last_sentence_played_is_left_out() -> None:
    assert fresh(("All right.", "Understood.", "Noted."), "Understood.") == ("All right.", "Noted.")


def test_a_single_sentence_is_played_again() -> None:
    assert fresh(("All right.",), "All right.") == ("All right.",)


def test_every_sentence_is_fresh_before_any_was_played() -> None:
    assert fresh(("All right.", "Understood."), None) == ("All right.", "Understood.")
