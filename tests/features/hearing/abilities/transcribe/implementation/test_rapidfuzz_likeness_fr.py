import pytest

from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules, Saying, is_echo
from voice_bridge.features.hearing.abilities.transcribe.implementation.rapidfuzz_likeness import RapidfuzzLikeness

LIKENESS = RapidfuzzLikeness()
RULES = EchoRules(window=20.0, fewest_words=4, likeness=0.75)
SAID = (
    "Pour que l'essai ait un sens, le micro du téléphone doit rester ouvert.",
    "J'ai reçu des mots de moi.",
    "Encore l'écho. Remettons le casque.",
    "Le pont m'entend.",
    "J'ai reçu au moins deux de mes phrases comme si elles venaient de toi.",
    "Remets ton casque.",
    "Tu préfères la version courte ou la version longue ?",
    "Continue.",
    "Je regarde dans tes notes.",
)


def recently_said() -> tuple[Saying, ...]:
    return tuple(Saying(sentence=sentence, at=float(rank)) for rank, sentence in enumerate(SAID))


def heard_back(text: str) -> bool:
    return is_echo(text, recently_said(), float(len(SAID)), RULES, LIKENESS)


@pytest.mark.parametrize(
    "text",
    [
        "que l'essai est un sens le milieu.",
        "J'ai reçu les mots de moi.",
        "Encore l'écho. Remettons...",
        "Le pont m'entend. J'ai reçu au moins deux de mes phrases comme si elles venaient de toi. Remets ton casse.",
        "Continue.",
    ],
)
def test_the_echoes_heard_in_the_trial_are_recognised(text: str) -> None:
    assert heard_back(text)


@pytest.mark.parametrize(
    "text",
    [
        "Oui.",
        "La version longue.",
        "Regarde dans mes notes de réunion d'hier.",
        "Non attends, je voulais parler du budget de la maison.",
        "Le pont m'entend. Attends, je voulais parler du budget de la maison.",
    ],
)
def test_the_speakers_own_words_are_not_taken_for_an_echo(text: str) -> None:
    assert not heard_back(text)
