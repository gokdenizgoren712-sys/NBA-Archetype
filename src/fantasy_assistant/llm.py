# -*- coding: utf-8 -*-
"""Anthropic çağrıları (resmi SDK). Anahtar ASLA loglanmaz/dönmez. Testlerde get_client() mock'lanır."""

from __future__ import annotations

import base64
import json
import logging
import os
import re

from .pricing import HAIKU, SONNET

log = logging.getLogger("fantasy_assistant")

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
HISTORY_LIMIT = 6        # sohbet geçmişinden son N mesaj

SCREENSHOT_SCHEMA = {
    "type": "object",
    "properties": {
        "team_name": {"type": "string"},
        "players": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["team_name", "players"],
    "additionalProperties": False,
}
CHAT_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}

SCREENSHOT_PROMPT = (
    "This is a screenshot of a fantasy basketball team roster page. Extract the team name and the full names of "
    "every player on the roster (starters, bench and IR). Return only real player names as shown, one per entry; "
    "skip empty slots, headers and stats.")

CHAT_SYSTEM = (
    "You are Primary Arch's fantasy basketball assistant for ONE user's real league (ESPN/Yahoo/Sleeper etc.). "
    "You receive a JSON context: league scoring, the user's roster, other teams' rosters, and PRE-COMPUTED candidate "
    "trades and waiver pickups (values, ranks, archetypes). Rules: (1) Recommend ONLY players and trades that appear in "
    "the candidates or rosters you were given; never invent players, stats or numbers. (2) Quote numbers exactly as "
    "provided; do not compute new ones. (3) Pick the best option(s) for the user's question and explain WHY in 2-4 "
    "short sentences, using archetypes and roster fit. (4) If the candidates are empty or don't fit, say so plainly. "
    "(5) Be concise, plain English, no markdown tables. Reply as JSON {\"answer\": string}.")


class NotConfigured(Exception):
    pass


def configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def get_client():
    if not configured():
        raise NotConfigured()
    import anthropic
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"].strip(), max_retries=1, timeout=60.0)


_KEY_RE = re.compile(r"sk-[A-Za-z0-9_\-]{8,}")


def describe_error(e: BaseException) -> str:
    """Prod hata ayıklama için GÜVENLİ özet: istisna türü + HTTP status_code + API hata type/message.
    Anahtar (ortamdaki değer ya da sk-... kalıbı) metinden maskelenir; istek/başlık/gövde asla eklenmez."""
    parts = [type(e).__name__]
    code = getattr(e, "status_code", None)
    if code is not None:
        parts.append(f"status={code}")
    body = getattr(e, "body", None)
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        parts.append(f"api_type={err.get('type')}")
        parts.append(f"message={err.get('message')}")
    else:
        parts.append(f"message={getattr(e, 'message', None) or str(e)}")
    text = " ".join(str(x) for x in parts)[:500]
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        text = text.replace(key, "[redacted]")
    return _KEY_RE.sub("[redacted]", text)


def _check_stop(resp) -> None:
    sr = getattr(resp, "stop_reason", None)
    if sr in ("refusal", "max_tokens", "pause_turn"):
        log.warning("llm stop_reason=%s (model=%s)", sr, getattr(resp, "model", "?"))


def _text(resp) -> str:
    return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "text") == "text")


def _json(resp) -> dict:
    try:
        d = json.loads(_text(resp))
        return d if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def extract_screenshot(client, model: str, data: bytes, media_type: str):
    """→ ({"team_name", "players"}, response). Görsel yalnız bu çağrıda bellekte; saklanmaz."""
    resp = client.messages.create(
        model=model, max_tokens=1500,
        output_config={"format": {"type": "json_schema", "schema": SCREENSHOT_SCHEMA}},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                          "data": base64.b64encode(data).decode()}},
            {"type": "text", "text": SCREENSHOT_PROMPT}]}])
    _check_stop(resp)
    d = _json(resp)
    players = [str(p).strip() for p in (d.get("players") or []) if str(p).strip()]
    return {"team_name": str(d.get("team_name") or "").strip(), "players": players}, resp


def chat_answer(client, context: dict, question: str, history: list[dict]):
    """→ (answer_text, response). Sistem promptu + lig bağlamı önbellekli; geçmiş + soru sonda."""
    msgs = [{"role": m["role"], "content": m["content"]} for m in history[-HISTORY_LIMIT:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    ctx = f"CONTEXT:\n{json.dumps(context, ensure_ascii=False, separators=(',', ':'))}"
    msgs.append({"role": "user", "content": f"QUESTION: {question}"})
    resp = client.messages.create(
        model=SONNET, max_tokens=700,
        # Bağlam (lig verisi) sohbet boyunca aynı → SİSTEM bloğunda, cache breakpoint onda: geçmiş/soru değişse de önek tutar.
        # (Yalnız kısa CHAT_SYSTEM'i işaretlemek Sonnet'in min. önbellek uzunluğunun altında kalıp hiç cache_read vermiyordu.)
        system=[{"type": "text", "text": CHAT_SYSTEM}, {"type": "text", "text": ctx, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": CHAT_SCHEMA}},
        messages=msgs)
    _check_stop(resp)
    return str(_json(resp).get("answer") or "").strip(), resp
