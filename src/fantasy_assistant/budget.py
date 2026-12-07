# -*- coding: utf-8 -*-
"""Maliyet limiti: aylık bütçe (%95'te dur), günlük hız sınırı (bütçe/15), kişi başı aylık kota.

Tüm sınırlar llm_usage tablosundan okunur (çağrı SONRASI response.usage'dan yazılır). Zaman UTC; ay 1'inde sıfırlanır.
Env her çağrıda okunur (test ve çalışma zamanında ayarlanabilir)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone

STOP_AT = 0.95          # aylık bütçenin bu oranında yeni çağrı yok
DAILY_DIVISOR = 15      # günlük harcama üst sınırı = bütçe / 15

MONTH_MSG = "The assistant's monthly limit has been reached — it resets on the 1st. Thanks for your patience!"
DAY_MSG = "The assistant is very busy today and has hit its daily limit. Please try again tomorrow."


def _f(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


def monthly_budget() -> float:
    return _f("MONTHLY_BUDGET_USD", 40.0)


def quota_limit(kind: str) -> int:
    return int(_f("FA_CHAT_QUOTA", 100)) if kind == "chat" else int(_f("FA_SCREENSHOT_QUOTA", 20))


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _ts(d: datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


def month_start(now: datetime | None = None) -> str:
    return _ts(_now(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0))


def day_start(now: datetime | None = None) -> str:
    return _ts(_now(now).replace(hour=0, minute=0, second=0, microsecond=0))


def spend_since(conn, since: str, user_id: int | None = None) -> float:
    q, a = "SELECT COALESCE(SUM(usd),0) FROM llm_usage WHERE created_at >= ?", [since]
    if user_id is not None:
        q, a = q + " AND user_id = ?", a + [user_id]
    return float(conn.execute(q, a).fetchone()[0])


def user_used(conn, user_id: int, kind: str, now: datetime | None = None) -> int:
    """Bu ay kullanıcının kota sayan çağrıları (fallback yeniden denemesi `counts=0`)."""
    return int(conn.execute(
        "SELECT COUNT(*) FROM llm_usage WHERE user_id=? AND kind=? AND counts=1 AND created_at >= ?",
        (user_id, kind, month_start(now))).fetchone()[0])


def month_spend_pct(conn, now: datetime | None = None) -> float:
    b = monthly_budget()
    return round(100.0 * spend_since(conn, month_start(now)) / b, 2) if b > 0 else 100.0


def user_quota_left(conn, user_id: int, now: datetime | None = None) -> dict[str, int]:
    return {k: max(0, quota_limit(k) - user_used(conn, user_id, k, now)) for k in ("chat", "screenshot")}


@dataclass
class Decision:
    ok: bool
    code: str = "ok"          # ok | month_limit | day_limit | user_quota
    message: str = ""


def check(conn, user_id: int, kind: str, now: datetime | None = None, quota: bool = True) -> Decision:
    b = monthly_budget()
    if b <= 0 or spend_since(conn, month_start(now)) >= STOP_AT * b:
        return Decision(False, "month_limit", MONTH_MSG)
    if spend_since(conn, day_start(now)) >= b / DAILY_DIVISOR:
        return Decision(False, "day_limit", DAY_MSG)
    if quota and user_used(conn, user_id, kind, now) >= quota_limit(kind):
        what = "chat messages" if kind == "chat" else "screenshots"
        return Decision(False, "user_quota", f"You've used all {quota_limit(kind)} {what} for this month — your quota resets on the 1st.")
    return Decision(True)


def record(conn, user_id: int, kind: str, model: str, tokens: dict[str, int], usd: float,
           counts: bool = True, now: datetime | None = None) -> None:
    conn.execute(
        "INSERT INTO llm_usage (user_id, kind, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,"
        " usd, counts, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user_id, kind, model, tokens["input"], tokens["output"], tokens["cache_read"], tokens["cache_write"],
         usd, 1 if counts else 0, _ts(_now(now))))
    conn.commit()


def uncount_last(conn, user_id: int, kind: str) -> None:
    """Kullanıcının son `kind` satırını kotadan düş (harcama kalır, yalnız counts=0). Okunamayan ekran görüntüsü için."""
    conn.execute("UPDATE llm_usage SET counts=0 WHERE id=(SELECT MAX(id) FROM llm_usage WHERE user_id=? AND kind=? AND counts=1)",
                 (user_id, kind))
    conn.commit()
