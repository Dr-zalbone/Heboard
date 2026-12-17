"""Runs the shared tests/agreement_cases.tsv file."""
from pathlib import Path

import pytest

from engine import Engine
from engine.agreement import Agreement
from engine.morph import Morph

CASES = Path(__file__).with_name("agreement_cases.tsv")


def load_cases():
    rows = []
    for line in CASES.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or line.startswith("context\t"):
            continue
        context, word, fix, tier, status, note = line.split("\t")
        marks = [pytest.mark.xfail(reason=note, strict=False)] if status == "gap" else []
        rows.append(pytest.param(context, word, fix, tier, id=f"{context}|{word}", marks=marks))
    return rows


@pytest.fixture(scope="session")
def agr():
    return Agreement(Engine.load(), Morph.load())


@pytest.mark.parametrize("context,word,fix,tier", load_cases())
def test_case(agr, context, word, fix, tier):
    got = agr.check(context.split(), word)
    if not fix:
        assert got is None
    else:
        assert got is not None
        assert (got.word, got.tier) == (fix, tier)


def test_ambiguous_controller_offers_both_forms(agr):
    fix = agr.check(["המורה"], "אמרו")
    assert (fix.word, fix.tier, fix.also) == ("אמר", "suggest", "אמרה")
    assert agr.check(["הבנות"], "משחקים").also is None  # auto: one clear form
