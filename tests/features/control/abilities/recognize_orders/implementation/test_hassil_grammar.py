from typing import Final

import pytest

from voice_bridge.configuration.language import language_pack
from voice_bridge.configuration.settings import Language
from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    Named,
    standard_domains,
)
from voice_bridge.features.control.abilities.recognize_orders.implementation.hassil_grammar import hassil_grammar

NAMED: Final = (Named(alias="Player", domains=("media_player",)), Named(alias="Timer", domains=()))
OWN: Final = {"stop": ("stop {name}",), "quit": ("quit {name}",), "empty": ()}
PACKS: Final = ("ar", "de", "en", "es", "fr", "hi", "it", "nl", "pt")


def heard(language: str, text: str) -> Intent | None:
    return hassil_grammar(language, OWN, standard_domains(), NAMED)(text)


def test_a_sentence_of_home_assistant_names_its_intent_and_tool() -> None:
    assert heard("en", "pause the Player") == Intent(name="HassMediaPause", tool="Player", slots=())


def test_a_french_sentence_of_home_assistant_is_heard_too() -> None:
    assert heard("fr", "mets Player en pause") == Intent(name="HassMediaPause", tool="Player", slots=())


def test_a_number_heard_comes_with_its_slot() -> None:
    assert heard("en", "set Player volume to 40%") == Intent(
        name="HassSetVolume", tool="Player", slots=(("volume_level", 40.0),)
    )


def test_an_own_sentence_adds_an_intent() -> None:
    assert heard("en", "stop Player") == Intent(name="stop", tool="Player", slots=())


def test_a_tool_outside_the_domain_of_an_intent_is_not_heard() -> None:
    assert heard("en", "stop Timer") is None


def test_an_intent_outside_the_standards_is_left_out() -> None:
    assert heard("en", "turn off Player") is None


def test_a_sentence_without_a_name_is_an_intent_without_a_tool() -> None:
    assert heard("en", "pause") == Intent(name="HassMediaPause", tool=None, slots=())


def test_a_volume_without_a_name_comes_with_its_slot() -> None:
    assert heard("fr", "règle le volume à 30%") == Intent(
        name="HassSetVolume", tool=None, slots=(("volume_level", 30.0),)
    )


def test_a_sentence_without_a_name_but_with_a_place_is_not_heard() -> None:
    assert heard("en", "pause in the kitchen") is None


UNNAMED_FR: Final = (
    ("pause", "HassMediaPause"),
    ("mets la musique en pause", "HassMediaPause"),
    ("reprends la musique", "HassMediaUnpause"),
    ("suivant", "HassMediaNext"),
    ("chanson suivante", "HassMediaNext"),
    ("précédent", "HassMediaPrevious"),
)


@pytest.mark.parametrize(("text", "intent"), UNNAMED_FR)
def test_french_orders_without_a_name_are_heard(text: str, intent: str) -> None:
    assert heard("fr", text) == Intent(name=intent, tool=None, slots=())


def test_a_language_home_assistant_does_not_know_keeps_the_own_sentences() -> None:
    assert heard("xx", "quit Player") == Intent(name="quit", tool="Player", slots=())


@pytest.mark.parametrize("language", PACKS)
def test_every_language_of_the_packs_is_heard_without_a_missing_list(language: str) -> None:
    assert heard(language, "Player Player Player") is None


SAID: Final[tuple[tuple[Language, str, str], ...]] = (
    ("en", "stop Player", "stop"),
    ("en", "quit Player", "quit"),
    ("fr", "Arrête Player.", "stop"),
    ("fr", "Quitte Player.", "quit"),
    ("de", "Stoppe Player.", "stop"),
    ("de", "Beende Player.", "quit"),
    ("es", "Para Player.", "stop"),
    ("es", "Cierra Player.", "quit"),
    ("it", "Ferma Player.", "stop"),
    ("it", "Chiudi Player.", "quit"),
    ("nl", "Stop Player.", "stop"),
    ("nl", "Sluit Player af.", "quit"),
    ("pt", "Pare Player.", "stop"),
    ("pt", "Feche Player.", "quit"),
    ("ar", "أوقف Player", "stop"),
    ("ar", "أغلق Player", "quit"),
    ("hi", "Player रोको", "stop"),
    ("hi", "Player बंद करो", "quit"),
)


@pytest.mark.parametrize(("language", "text", "intent"), SAID)
def test_the_orders_of_every_language_pack_are_heard(language: Language, text: str, intent: str) -> None:
    grammar = hassil_grammar(language, language_pack(language).orders, standard_domains(), NAMED)
    assert grammar(text) == Intent(name=intent, tool="Player", slots=())


FRENCH_DEVICES: Final = (
    Named(alias="lecteur", domains=("media_player",)),
    Named(alias="orgue", domains=("media_player",)),
)
ARTICLES_FR: Final = (
    ("arrête le lecteur", "stop", "lecteur"),
    ("quitte le lecteur", "quit", "lecteur"),
    ("arrête lecteur", "stop", "lecteur"),
    ("quitte lecteur", "quit", "lecteur"),
    ("arrête la lecteur", "stop", "lecteur"),
    ("ferme l'orgue", "quit", "orgue"),
    ("stoppe l'orgue", "stop", "orgue"),
)


@pytest.mark.parametrize(("text", "intent", "tool"), ARTICLES_FR)
def test_a_french_order_takes_an_optional_article_before_the_name(text: str, intent: str, tool: str) -> None:
    grammar = hassil_grammar("fr", language_pack("fr").orders, standard_domains(), FRENCH_DEVICES)
    assert grammar(text) == Intent(name=intent, tool=tool, slots=())
