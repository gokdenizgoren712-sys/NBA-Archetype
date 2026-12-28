# -*- coding: utf-8 -*-
"""Model fiyatları — TEK YER. Birim: milyon token başına USD."""

from __future__ import annotations

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"

# input / output / cache_read / cache_write (5 dk önbellek yazımı = 1.25× input)
PRICES: dict[str, dict[str, float]] = {
    HAIKU: {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
    SONNET: {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
}


def usage_tokens(usage) -> dict[str, int]:
    """SDK usage nesnesi (ya da dict) → dört sayaç. Eksik/None alanlar 0."""
    def g(name: str) -> int:
        v = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, 0)
        return int(v or 0)
    return {"input": g("input_tokens"), "output": g("output_tokens"),
            "cache_read": g("cache_read_input_tokens"), "cache_write": g("cache_creation_input_tokens")}


def usd_cost(model: str, tokens: dict[str, int]) -> float:
    """Bilinmeyen model → en pahalı fiyat (bütçeyi eksik saymaktansa fazla sayarız)."""
    p = PRICES.get(model) or PRICES[SONNET]
    return sum(tokens.get(k, 0) * p[k] for k in ("input", "output", "cache_read", "cache_write")) / 1_000_000
