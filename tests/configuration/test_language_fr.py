from collections.abc import Callable

import pytest

from aican.configuration.language import language_pack
from aican.configuration.settings import Language
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.noise import Hallucinations, is_noise
from aican.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked

type RouteOf = Callable[[Language, str], str]


def said(*parts: str) -> str:
    return " ".join(parts)


def test_french_is_spoken_with_a_french_voice() -> None:
    assert language_pack("fr").voice == "fr_female"


def test_french_greets_in_french() -> None:
    assert "Je t'écoute." in language_pack("fr").greetings


def test_french_describes_the_end_of_session_tool_in_french() -> None:
    assert language_pack("fr").end_tool_description.startswith("Dire au revoir")


def test_french_tells_claude_that_the_board_gives_each_agents_latest_action() -> None:
    assert "dernière action" in language_pack("fr").board_tool_description


def test_french_knows_the_subtitle_credit_hallucination() -> None:
    assert "sous-titrage" in language_pack("fr").hallucination_prefixes


def test_french_knows_the_thanks_for_watching_hallucination() -> None:
    pack = language_pack("fr")
    hallucinations = Hallucinations(texts=pack.hallucinations, prefixes=pack.hallucination_prefixes)
    assert is_noise("Merci d'avoir regardé cette vidéo !", hallucinations)


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop, est-ce que tu peux arrêter ?", "stop"),
        ("C'est parti.", "go_ahead"),
        ("Lance-toi.", "go_ahead"),
        ("Oui, fais-le.", "go_ahead"),
        ("Oui, c'est bien.", "yes"),
        ("Je garde.", "yes"),
        ("Arrête !", "stop"),
        ("Bon, on laisse ça de côté, arrête de chercher.", "stop"),
        ("Hé, tu peux t'arrêter là ?", "stop"),
        ("Est-ce que tu m'entends ?", "presence"),
        ("Il y a un truc qui coupe.", "problem"),
        ("Tu es...", "unfinished"),
        ("Bon travail.", "compliment"),
        ("Bravo, tu as bien travaillé.", "compliment"),
        ("Super boulot.", "compliment"),
        ("Merci beaucoup.", "thanks"),
        ("Ok, on va mettre fin à la conversation.", "end"),
        ("Là, j'ai redémarré le pont.", "presence"),
        ("Ça y est, j'ai redémarré.", "presence"),
        ("Tu m'entends ?", "presence"),
        ("J'ai une idée…", "idea_coming"),
        ("Je pensais à un truc.", "idea_coming"),
        ("On pourrait utiliser un autre outil.", "idea"),
        ("On s'arrête là.", "end"),
        ("On s'arrête là pour le moment.", "end"),
        ("Merci pour le coup de main.", "thanks"),
        ("Tu as fait du bon boulot.", "compliment"),
        ("Il me vient une idée.", "idea_coming"),
        ("Vas-y, tu peux lancer.", "go_ahead"),
        ("Oui, ça me convient.", "yes"),
        ("Est-ce que tu peux lire le Wikipédia sur la Savoie ?", "request"),
        ("Et donc, qu'est-ce que c'est la suite ?", "question"),
        ("Non.", "no"),
        ("C'est exactement ça.", "yes"),
        ("On peut lancer ça maintenant.", "go_ahead"),
        (
            "Oui, c'est plus clair. Si c'est faisable dans un temps raisonnable, on peut lancer ça maintenant.",
            "go_ahead",
        ),
        (
            said(
                "Ouais ça me va, prépare ça maintenant et on verra ça demain quand je cours, quand j'irai courir.",
                "Mais tu peux déjà préparer ça maintenant et on l'activera quand on redémarrera le pont.",
            ),
            "go_ahead",
        ),
    ],
)
def test_french_words_take_the_route_of_their_meaning(
    words: str, expected: str, route_of: Callable[[Language, str], str]
) -> None:
    assert route_of("fr", words) == expected


@pytest.mark.parametrize(
    "words",
    [
        "Mais sans que ce soit nécessairement stop.",
        "J'ai pas dit stop parce que t'es allé super vite, donc il n'y avait rien à stopper.",
        "Oui, ça s'est bien arrêté.",
        "Est-ce que tu as eu le temps de lire l'article sur la Savoie ou tu t'es arrêté avant ?",
        "Ok on commence par le stop",
        "Allez, c'est parti.",
        "Vas-y, lance.",
        "On laisse comme ça.",
        "On laisse.",
        "On s'arrête là.",
        "Non, on laisse ça comme ça.",
    ],
)
def test_french_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("fr", words) != "stop"


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Arrête, Velsi.", "stop"),
        ("Arrête VLC.", "neutral"),
        ("Tu peux l'arrêter, c'est bon.", "stop"),
    ],
)
def test_french_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("fr", words) == expected


@pytest.mark.parametrize(
    "words",
    [
        said(
            "C'est dommage que dans les moments longs comme ça,",
            "tu ne puisses pas me dire ce qui est en train de se passer.",
        ),
        said(
            "Tu ne m'as peut-être pas entendu parce qu'il y a eu encore un problème avec Mumble.",
            "Mais je voulais dire que j'ai validé dans mes notes les réponses de validation.",
        ),
        said(
            "Non, je cherche vraiment à accélérer, fluidifier la conversation. Tu m'as parlé des 1,2 secondes.",
            "Je veux en savoir plus sur pourquoi on a mis ça en place, à quoi ça sert.",
        ),
        said(
            "Ah oui, je voulais te dire que dans mes notes aussi,",
            "j'ai relu valider, trier, filtrer, ajouter les éléments du...",
        ),
    ],
)
def test_french_words_close_to_no_route_get_the_neutral_acknowledgement(words: str, route_of: RouteOf) -> None:
    assert route_of("fr", words) == "neutral"


@pytest.mark.parametrize(
    "words",
    [
        "Les nouveaux seuils sont-ils activés ?",
        "Est-ce que les voix sont synthétisées plus rapidement qu'elles ne prennent de temps à prononcer ?",
        said(
            "Sur le ticket de 44 qui parlait de la fluidification de la parole,",
            "il resterait quoi à faire qu'on n'a pas encore abordé ?",
        ),
        "Est-ce que tu peux regarder ce qui reste à faire sur 10-44 ?",
    ],
)
def test_french_questions_close_to_no_route_get_the_neutral_acknowledgement_for_a_question(
    words: str, route_of: RouteOf
) -> None:
    assert route_of("fr", words) == "neutral_question"


@pytest.mark.parametrize("sentence", ["Ah, OK.", "Je vois."])
def test_the_french_neutral_acknowledgement_does_not_react_to_news(sentence: str) -> None:
    assert sentence not in language_pack("fr").neutral_acknowledgements


def test_french_refuses_tools_in_french() -> None:
    assert "arrêter" in language_pack("fr").stop_refusal


def test_french_asks_the_main_agent_to_delegate_in_french() -> None:
    assert "arrière-plan" in language_pack("fr").delegation_refusal


def test_french_announces_two_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.at_work[0] == "Deux tâches en cours."


def test_french_announces_ten_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.at_work[-1] == "Dix tâches en cours."


def test_french_announces_more_than_ten_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.many_at_work == "Plus de dix tâches en cours."


def test_french_warns_that_the_voice_is_lost_in_french() -> None:
    assert language_pack("fr").voice_lost.startswith("Je n'ai plus de voix")


def test_french_says_that_the_speech_synthesizer_is_starting_in_french() -> None:
    assert language_pack("fr").voice_starting == "Lancement du synthétiseur vocal en cours."


def test_french_says_that_it_is_ready_to_start_in_french() -> None:
    assert language_pack("fr").voice_ready == "Prêt à démarrer."


def test_french_says_that_claude_code_does_not_answer_in_french() -> None:
    assert language_pack("fr").unanswered.startswith("Claude ne répond pas")


def test_french_describes_the_board_tool_in_french() -> None:
    assert language_pack("fr").board_tool_description.startswith("Lire le tableau des agents")


def test_french_describes_the_play_tool_in_french() -> None:
    assert language_pack("fr").play_tool_description.startswith("Faire écouter un fichier audio")


@pytest.mark.parametrize("words", ["Oui.", "Ouais, ouais.", "Hm.", "Mmh.", "D'accord.", "Ah oui !", "OK.", "C'est ça."])
def test_french_words_of_approval_approve(words: str) -> None:
    assert approves(words, language_pack("fr").approvals)


@pytest.mark.parametrize("words", ["Non.", "Attends.", "Ou alors…", "Stop.", "Oui, mais non.", "Vas-y."])
def test_french_words_that_say_more_do_not_approve(words: str) -> None:
    assert not approves(words, language_pack("fr").approvals)


def french_phrase(phrase: str) -> str | PhraseRefused:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    return checked(phrase, PhraseRules(forbidden=phrasing.forbidden), last=None)


@pytest.mark.parametrize(
    "phrase",
    [
        "Oui, je t'entends bien.",
        "Super, je t'écoute.",
        "Parfait, je te suis.",
        "Je t\N{RIGHT SINGLE QUOTATION MARK}écoute, continue.",
        "J'ai bien compris.",
        "C'est noté.",
        "Bien reçu.",
        "D'accord, vas-y.",
        "Pas de souci, je reste là.",
        "Je m'en occupe.",
        "Bien reçu, je regarde ça.",
        "Je n'ai pas dit ça, désolé.",
        "Pardon, je ralentis.",
        "Bien compris, je garde celle-ci.",
        "Très bien, j'ai saisi ta question sur la configuration du pont.",
    ],
)
def test_french_says_a_written_acknowledgement_in_the_first_person_or_with_an_apology_whatever_its_length(
    phrase: str,
) -> None:
    assert french_phrase(phrase) == phrase


@pytest.mark.parametrize(
    "phrase",
    [
        "Bien reçu, je transmets.",
        "D'accord, j'arrête.",
        "C'est noté, on part sur le 44 !",
        "Compris, je vérifie tout de suite.",
        "À bientôt !",
        "Je suis ton assistant.",
        "OK, compris.",
        "Stop, compris.",
    ],
)
def test_french_refuses_a_written_acknowledgement_that_promises_stops_or_speaks_of_itself(phrase: str) -> None:
    assert isinstance(french_phrase(phrase), PhraseRefused)


def test_french_tells_the_model_to_promise_nothing() -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert "ne promets aucune action" in phrasing.prompt


def test_french_asks_the_model_for_a_short_sentence_without_a_hard_limit() -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert "une phrase courte, une dizaine de mots au plus en général" in phrasing.prompt


@pytest.mark.parametrize("words", ["flou", "je regarde", "je m'en occupe", "je vérifie", "un à cinq mots"])
def test_french_gives_the_model_no_words_to_copy(words: str) -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert words not in phrasing.prompt
