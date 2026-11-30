from voice_bridge.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked

RULES = PhraseRules(most_words=5, forbidden=(r"\bI will\b", r"\bassistant\b"))


def test_a_refused_phrase_keeps_what_was_written() -> None:
    assert checked(" Got it. Go on. ", RULES, last=None) == PhraseRefused(
        reason="several sentences", phrase="Got it. Go on.", matched=None
    )


def test_a_forbidden_phrase_names_the_words_that_matched() -> None:
    assert checked("I WILL see.", RULES, last=None) == PhraseRefused(
        reason="forbidden", phrase="I WILL see.", matched="I WILL"
    )


def test_an_ellipsis_at_the_end_is_one_sentence() -> None:
    assert checked("Go on\N{HORIZONTAL ELLIPSIS}", RULES, last=None) == "Go on\N{HORIZONTAL ELLIPSIS}"


def test_a_question_mark_inside_ends_a_sentence() -> None:
    assert checked("Really? Go on.", RULES, last=None) == PhraseRefused(
        reason="several sentences", phrase="Really? Go on.", matched=None
    )


def test_a_closing_quote_after_the_end_is_one_sentence() -> None:
    assert checked('"Got it."', RULES, last=None) == "Got it."


def test_a_phrase_other_than_the_last_is_said() -> None:
    assert checked("Go on.", RULES, last="Got it.") == "Go on."


def test_without_forbidden_words_any_short_sentence_is_said() -> None:
    assert checked("I will see.", PhraseRules(most_words=5, forbidden=()), last=None) == "I will see."


def test_a_phrase_refused_for_another_reason_still_names_a_forbidden_word() -> None:
    assert checked("I will. Sure.", RULES, last=None) == PhraseRefused(
        reason="several sentences", phrase="I will. Sure.", matched="I will"
    )


def test_a_phrase_keeps_its_own_first_and_last_letters() -> None:
    assert checked("Xavier, go on X", RULES, last=None) == "Xavier, go on X"
