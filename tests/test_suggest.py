import pytest

from engine import Engine
from engine.suggest import edit_cost


@pytest.fixture(scope="session")
def eng():
    return Engine.load()


def test_costs_are_hebrew_aware():
    assert edit_cost("שלומ", "שלום") < edit_cost("שלוע", "שלום")   # final form
    assert edit_cost("עכשיו", "אכשיו") < edit_cost("עכשיו", "גכשיו")  # א/ע
    assert edit_cost("ספר", "סיפר") < 1.0                            # ktiv male yod
    assert edit_cost("כמה", "כמע") < edit_cost("כמה", "כמש")          # adjacent key


def test_valid_word_has_no_corrections(eng):
    assert eng.suggest("ומכמה") == []


@pytest.mark.parametrize("typo,expected", [
    ("ומכמע", "ומכמה"),
    ("וכשהגעטי", "וכשהגעתי"),
    ("ואינטרפולצייה", "ואינטרפולציה"),
    ("ומהביית", "ומהבית"),
    ("שבביתט", "שבבית"),   # extra adjacent key
    ("כמע", "כמה"),
    ("שלומ", "שלום"),
])
def test_top_suggestion(eng, typo, expected):
    assert eng.suggest(typo)[0] == expected


def test_suggestions_are_valid_words(eng):
    for s in eng.suggest("ומכמע"):
        assert eng.is_valid(s)
