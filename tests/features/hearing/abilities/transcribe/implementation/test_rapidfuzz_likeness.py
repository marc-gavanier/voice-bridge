from voice_bridge.features.hearing.abilities.transcribe.implementation.rapidfuzz_likeness import RapidfuzzLikeness

LIKENESS = RapidfuzzLikeness()


def test_the_same_words_are_wholly_alike() -> None:
    assert LIKENESS.of("go on", "go on") == 1.0


def test_words_with_no_letter_in_common_are_not_alike() -> None:
    assert LIKENESS.of("abc", "xyz") == 0.0


def test_a_fragment_is_wholly_inside_the_sentence_it_comes_from() -> None:
    assert LIKENESS.inside("the long version", "do you prefer the short version or the long version") == 1.0


def test_a_fragment_is_less_like_the_whole_sentence() -> None:
    assert LIKENESS.of("the long version", "do you prefer the short version or the long version") < 1.0


def test_half_of_the_letters_in_common_are_half_alike() -> None:
    assert LIKENESS.of("abcd", "abef") == 0.5
