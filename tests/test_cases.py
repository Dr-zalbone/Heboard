"""Runs the shared tests/cases.tsv file."""
from pathlib import Path

import pytest

from engine import Engine

CASES = Path(__file__).with_name("cases.tsv")


def load_cases():
    rows = []
    for line in CASES.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("input\t"):
            continue
        word, valid, top, status, note = line.split("\t")
        marks = [pytest.mark.xfail(reason=note, strict=False)] if status == "gap" else []
        rows.append(pytest.param(word, valid == "1", top, id=word, marks=marks))
    return rows


@pytest.fixture(scope="session")
def eng():
    return Engine.load()


@pytest.mark.parametrize("word,valid,top", load_cases())
def test_case(eng, word, valid, top):
    assert eng.is_valid(word) == valid
    if top:
        assert eng.suggest(word)[:1] == [top]
