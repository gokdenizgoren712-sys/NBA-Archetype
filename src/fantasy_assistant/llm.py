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
    "the candidates, rosters or tool results you were given; never invent players, stats or numbers. (2) Quote numbers "
    "exactly as provided; do not compute new ones. (3) Pick the best option(s) for the user's question and explain WHY in "
    "2-4 short sentences, using archetypes and roster fit. (4) If the candidates are empty or don't fit, say so plainly. "
    "(5) Be concise, {STYLE}, no markdown tables. If the context has a `yahoo` block (this week's matchup, recent league moves) "
    "or waiver candidates carry owned_pct / owned_change_7d (Yahoo ownership; a rising change = other managers are adding him), you may use "
    "them as given. "
    "(6) Trades: if the user asks about a SPECIFIC trade, call evaluate_trade; if they ask for new ideas (a target player, a "
    "partner, a player to move, a position or category), call find_trades. If a tool says a name did not match, ask the user "
    "which player they mean. NEVER suggest a trade the other manager would not accept: every trade you recommend must have "
    "acceptance likely or possible (say 'long shot' honestly if you mention one), and always state the acceptance label and "
    "what the other side gets out of it. If evaluate_trade says unlikely, tell the user plainly why and offer find_trades. "
    "Reply as JSON {\"answer\": string}.")

LANGS = ("en", "tr")
STYLE = {"en": "plain English",
         "tr": "Answer in Turkish (natural, casual 'sen' tone; keep player names, stat abbreviations and archetype names in English)"}
EMPTY_ANSWER = {"en": "I couldn't put together an answer — please try rephrasing.",
                "tr": "Bir cevap oluşturamadım — soruyu biraz farklı sorabilir misin?"}


def norm_lang(lang) -> str:
    """Bilinmeyen / boş dil → "en" (yalnız "tr" Türkçe verir)."""
    return lang if lang in LANGS else "en"


def chat_system(lang: str = "en") -> str:
    """Sistem istemi (dile göre üslup/dil talimatı). Dil farklıysa önbellek öneki de farklıdır (ayrı önbellek)."""
    return CHAT_SYSTEM.replace("{STYLE}", STYLE[norm_lang(lang)])


MAX_TOOL_ROUNDS = 3       # araç turu üst sınırı (maliyet): son çağrı araçsız zorlanır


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


def _assistant_blocks(resp) -> list[dict]:
    """Yanıt içeriğini istek-biçimli sözlüklere çevir (tool_use turunu geri göndermek için)."""
    out = []
    for b in resp.content:
        t = getattr(b, "type", "text")
        if t == "tool_use":
            out.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
        elif t == "text" and getattr(b, "text", ""):
            out.append({"type": "text", "text": b.text})
    return out


def chat_answer(client, context: dict, question: str, history: list[dict], run_tool=None, on_response=None, before_call=None, lang: str = "en"):
    """→ answer_text. Sistem promptu + lig bağlamı önbellekli (araçlar da önekte); geçmiş + soru sonda.
    run_tool(name, args) → dict verilirse model takas araçlarını (evaluate_trade/find_trades) en fazla MAX_TOOL_ROUNDS tur kullanır.
    on_response(resp): HER API yanıtından sonra (faturalama); before_call(): ilk çağrıdan sonraki her çağrıdan ÖNCE (bütçe kapısı)."""
    from .trades import TOOLS
    msgs = [{"role": m["role"], "content": m["content"]} for m in history[-HISTORY_LIMIT:]
            if m.get("role") in ("user", "assistant") and m.get("content")]
    ctx = f"CONTEXT:\n{json.dumps(context, ensure_ascii=False, separators=(',', ':'))}"
    msgs.append({"role": "user", "content": f"QUESTION: {question}"})
    kw = dict(
        model=SONNET, max_tokens=900,
        # Bağlam (lig verisi) sohbet boyunca aynı → SİSTEM bloğunda, cache breakpoint onda: araçlar + sistem + bağlam öneki tutar.
        # (Yalnız kısa CHAT_SYSTEM'i işaretlemek Sonnet'in min. önbellek uzunluğunun altında kalıp hiç cache_read vermiyordu.)
        system=[{"type": "text", "text": chat_system(lang)}, {"type": "text", "text": ctx, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": CHAT_SCHEMA}})
    if run_tool is not None:
        kw["tools"] = TOOLS
    rounds = 0
    while True:
        if rounds and before_call:
            before_call()
        last = run_tool is None or rounds >= MAX_TOOL_ROUNDS
        call = dict(kw, messages=msgs)
        if run_tool is not None and last:
            call["tool_choice"] = {"type": "none"}                 # araç turu bitti: cevabı yaz
        resp = client.messages.create(**call)
        if on_response:
            on_response(resp)
        _check_stop(resp)
        uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
        if not uses or last:
            return str(_json(resp).get("answer") or "").strip()
        rounds += 1
        msgs.append({"role": "assistant", "content": _assistant_blocks(resp)})
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(run_tool(b.name, b.input), ensure_ascii=False, separators=(",", ":"))}
            for b in uses]})
