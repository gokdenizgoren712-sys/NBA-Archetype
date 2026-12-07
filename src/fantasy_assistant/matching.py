# -*- coding: utf-8 -*-
"""Ekran görüntüsünden okunan ham isim → bizim oyuncu havuzu (aksan/büyük-küçük harf/Jr. normalize)."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
FUZZY_MIN = 0.88


def fold(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s.replace("'", "").replace("’", "")).strip()


def norm(s) -> str:
    """fold + soyad ekleri (Jr., III) atılmış, tek boşluk."""
    s = str(s or "")
    if "," in s:                                          # "Tatum, Jayson"
        last, _, first = s.partition(",")
        s = f"{first.strip()} {last.strip()}"
    return " ".join(w for w in fold(s).split() if w not in SUFFIXES)


class NameIndex:
    """Havuz: iterable of (player_id, name). match() → (player_id | None, matched_name | None, confidence)."""

    def __init__(self, players):
        self.by_norm: dict[str, list[tuple[int, str]]] = {}
        self.items: list[tuple[str, int, str]] = []
        for pid, name in players:
            n = norm(name)
            self.by_norm.setdefault(n, []).append((int(pid), name))
            self.items.append((n, int(pid), name))

    def match(self, raw: str) -> tuple[int | None, str | None, float]:
        n = norm(raw)
        if not n:
            return None, None, 0.0
        hit = self.by_norm.get(n)
        if hit and len(hit) == 1:
            return hit[0][0], hit[0][1], 1.0
        # "J. Tatum" / "J Tatum": ilk harf + soyad, tekil ise
        parts = n.split()
        if len(parts) >= 2 and len(parts[0]) == 1:
            c = [(p, nm) for nn, p, nm in self.items if nn.split()[0][:1] == parts[0] and nn.split()[-1] == parts[-1]]
            if len(c) == 1:
                return c[0][0], c[0][1], 0.95
        best, second, bi = 0.0, 0.0, None
        for nn, pid, nm in self.items:
            r = SequenceMatcher(None, n, nn).ratio()
            if r > best:
                best, second, bi = r, best, (pid, nm)
            elif r > second:
                second = r
        if bi and best >= FUZZY_MIN and best - second >= 0.03:
            return bi[0], bi[1], round(best, 3)
        return None, None, round(best, 3)


def match_rate(results) -> float:
    """results: eşleşen player_id listesi (None = eşleşmedi)."""
    rs = list(results)
    return sum(1 for r in rs if r is not None) / len(rs) if rs else 0.0
