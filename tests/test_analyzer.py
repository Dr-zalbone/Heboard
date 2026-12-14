import pytest

from engine import Engine
from engine.prefixes import PREFIXES, PS_ALL


@pytest.fixture(scope="session")
def eng():
    return Engine.load()


def test_prefix_table_matches_hspell():
    # genprefixes.pl without interrogative he: spot-check a few masks
    assert PREFIXES[""] & PS_ALL
    assert "ומ" in PREFIXES and "וכשה" in PREFIXES and "ושב" in PREFIXES
    assert "מה" in PREFIXES          # me-ha (מהבית)
    assert "הה" not in PREFIXES


@pytest.mark.parametrize("word", [
    "ומכמה", "וכשהגעתי", "שבבית", "ואינטרפולציה", "כמה", "והבית",
    "ולכשיגיע", "שהמחשב", "מהבית", "וכשבאתי",
])
def test_valid(eng, word):
    assert eng.is_valid(word)


@pytest.mark.parametrize("word", [
    "ההגעתי",     # he hayedia before an inflected verb
    "לאכלתי",     # preposition before an inflected past verb
    "בשמרתי",
    "כמהה" + "ז",  # garbage
    "אינטרפולצה",
])
def test_invalid(eng, word):
    assert not eng.is_valid(word)


def test_analyze_returns_splits(eng):
    splits = eng.analyze("ומכמה")
    assert ("ומ", "כמה") in splits


def test_double_waw_after_prefix(eng):
    # base "ועד" written with doubled waw after ה
    assert eng.is_valid("הוועד")
    assert ("ה", "ועד") in eng.analyze("הוועד")
