from xml.etree import ElementTree

from greta_lab.greta.fml import to_fml


def intention_of(sentence: str) -> dict[str, str]:
    root = ElementTree.fromstring(to_fml(sentence).encode("utf-8"))
    elements = list(root.find("fml"))
    return elements[0].attrib if elements else {}


def test_no_intention_by_default() -> None:
    assert intention_of("Il fait beau & chaud.") == {}


def test_keywords() -> None:
    assert intention_of("Bonjour !")["type"] == "greet"
    assert intention_of("C'est à gauche.")["type"] == "onmyleft"
    assert intention_of("Plutôt à DROITE.")["prop_type"] == "here"


def test_beat_on_long_sentences_only() -> None:
    assert intention_of("Oui, tout à fait.") == {}
    long = "Je pense que nous pourrions en parler un peu plus longuement."
    assert intention_of(long)["type"] == "right"


def test_keyword_is_a_whole_word() -> None:
    assert intention_of("Elle est adroite.") == {}
