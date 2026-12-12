# -*- coding: utf-8 -*-
"""Duman testi: gerçek 2025-26 kartlarından iki deste (maaş ≤ SALARY_CAP) → match_ai.play_bots bitiyor."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT.as_posix())

from src.arcade import cards as C  # noqa: E402
from src.arcade import match as M  # noqa: E402
from src.arcade import match_ai as AI  # noqa: E402

SEASON = "2025-26"


def _deck(cs, start):
    """overall sırasında `start`'tan itibaren, maaş tavanına sığan 12 farklı oyuncu."""
    deck, spent = [], 0
    for c in cs[start:]:
        left = M.DECK_SIZE - len(deck) - 1
        if spent + c["salary"] + left * 4 <= M.SALARY_CAP:
            deck.append(c); spent += c["salary"]
        if len(deck) == M.DECK_SIZE:
            return deck
    pytest.skip("Yeterli kart yok")


def test_gercek_kartlarla_bot_maci_biter():
    cs = C.build_cards(SEASON)
    if len(cs) < 60 or cs[0]["estimated"]:
        pytest.skip("2025-26 skor dosyası yok")
    a, b = _deck(cs, 0), _deck(cs, 40)
    for d in (a, b):
        M.validate_deck(d)
        for k in ("id", "player_id", "name", "primary_arch", "class_group", "off", "dfn", "chem", "badges", "salary", "scores"):
            assert k in d[0]
    st = AI.play_bots(a, b, "smoke1", levels=("medium", "easy"))
    assert st["phase"] == "done" and st["winner"] in (0, 1)
