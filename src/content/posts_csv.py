# -*- coding: utf-8 -*-
"""Gönderi takvimi CSV ayrıştırıcısı (SAF): ekibin Excel'i (Türkçe başlıklar) ve sayfanın kendi dışa aktarımı.

parse(text) → {"rows": [{"line", "values": {alan: değer}, "errors": [..], "warnings": [..]}], "columns": [...], "ignored": [...]}
values yalnız DOLU hücreleri taşır: boş değer 0 değil, "yok" demektir (içe aktarma mevcut veriyi boşla ezmez).
match(rows, existing) → her satırı var olan bir gönderiyle eşler (aynı dosya iki kez yüklenince çoğalmasın).
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date

FORMATS = ("Reels", "Carousel", "Single image", "Story")
STATUSES = ("idea", "draft", "ready", "posted")
MAX_ROWS = 2000

INT_FIELDS = ("viewers", "sends", "likes", "comments", "saves", "profile_visits", "follows", "views")
FLOAT_FIELDS = ("duration_s", "non_follower_pct", "engagement_pct", "skip_pct", "avg_watch_s")
RESULT_FIELDS = INT_FIELDS + FLOAT_FIELDS + ("traffic_sources",)
PCT_FIELDS = ("non_follower_pct", "engagement_pct", "skip_pct")

# Başlık → alan. Anahtarlar norm() çıktısı biçiminde.
HEADERS = {
    "#": "ext_no", "tarih": "planned_date", "post": "title", "format": "format", "sure (sn)": "duration_s",
    "izleyici": "viewers", "takipci olmayan": "non_follower_pct", "etkilesim": "engagement_pct", "gonderme": "sends",
    "gecme orani": "skip_pct", "ort. izlenme (sn)": "avg_watch_s", "begeni": "likes", "yorum": "comments",
    "kaydetme": "saves", "profil ziyareti": "profile_visits", "takip": "follows", "goruntulenme": "views",
    "kaynak dagilimi": "traffic_sources", "notlar": "notes",
    # dışa aktarımın ek sütunları
    "saat": "planned_time", "durum": "status", "sorumlu": "owner", "metin": "caption", "instagram linki": "ig_url",
    # İngilizce karşılıklar
    "date": "planned_date", "time": "planned_time", "title": "title", "status": "status", "owner": "owner",
    "caption": "caption", "notes": "notes", "instagram link": "ig_url",
}
_FORMAT_ALIAS = {
    "reels": "Reels", "reel": "Reels", "carousel": "Carousel", "karusel": "Carousel", "kaydirmali": "Carousel",
    "single image": "Single image", "single": "Single image", "image": "Single image", "post": "Single image",
    "tek gorsel": "Single image", "gorsel": "Single image", "foto": "Single image", "fotograf": "Single image",
    "story": "Story", "hikaye": "Story",
}
_STATUS_ALIAS = {"fikir": "idea", "taslak": "draft", "hazir": "ready", "yayinlandi": "posted", "paylasildi": "posted"}


def norm(s: str) -> str:
    """Türkçe büyük/küçük ve aksan farkını siler: 'Takipçi  Olmayan' → 'takipci olmayan'."""
    s = (s or "").replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join(s.split())


def _unguard(s: str) -> str:
    """Dışa aktarımdaki formül korumasını geri al ('=x → =x)."""
    return s[1:] if re.match(r"^'[=+\-@]", s) else s


def parse_date(s: str) -> tuple[str, str | None]:
    """'2026-12-05', '05.12.2026', '5/12/2026 14:30' → (ISO gün, 'HH:MM'|None). Gün önce (Türkçe)."""
    s = s.strip()
    t = None
    m = re.search(r"[ T](\d{1,2}):(\d{2})(?::\d{2})?$", s)
    if m:
        t, s = f"{int(m[1]):02d}:{m[2]}", s[: m.start()].strip()
        if int(m[1]) > 23 or int(m[2]) > 59:
            raise ValueError("invalid time")
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s):
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})", s):
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if mo > 12 >= d:                      # ABD sırası (ay/gün) yalnız başka okunamıyorsa
            d, mo = mo, d
        y += 2000 if y < 100 else 0
    else:
        raise ValueError("unrecognized date")
    return date(y, mo, d).isoformat(), t


def parse_time(s: str) -> str:
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})(?::\d{2})?", s.strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise ValueError("unrecognized time")
    return f"{int(m[1]):02d}:{m[2]}"


def _suffix(s: str) -> tuple[str, int]:
    """'12,5 B' (bin) / '12K' / '1,2 Mn' → (sayı, çarpan)."""
    m = re.fullmatch(r"(.*?)\s*(mn|m|k|b|bin)", s, flags=re.IGNORECASE)
    if not m:
        return s, 1
    return m[1], 1_000_000 if m[2].lower() in ("m", "mn") else 1000


def _decimal(s: str) -> float:
    s = s.replace("\u00a0", "").replace(" ", "")
    if "," in s and "." in s:                 # sonda gelen ayraç ondalık
        thousands = "." if s.rfind(",") > s.rfind(".") else ","
        s = s.replace(thousands, "")
    v = float(s.replace(",", "."))
    if v != v or v in (float("inf"), float("-inf")) or v < 0:
        raise ValueError("not a positive number")
    return v


def parse_number(field: str, s: str):
    s = s.strip().replace("%", "").strip()
    if field in ("duration_s", "avg_watch_s"):
        if m := re.fullmatch(r"(\d+):([0-5]\d)", s):          # dk:sn
            return float(int(m[1]) * 60 + int(m[2]))
        s = re.sub(r"\s*(sn|s|sec)\.?$", "", s, flags=re.IGNORECASE)
    s, mult = _suffix(s)
    if field in INT_FIELDS:
        s = s.replace("\u00a0", "").replace(" ", "")
        if mult == 1 and re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
            return int(re.sub(r"[.,]", "", s))
        v = _decimal(s) * mult
        if abs(v - round(v)) > 1e-6:
            raise ValueError("expected a whole number")
        return int(round(v))
    v = round(_decimal(s) * mult, 4)
    if field == "non_follower_pct" and v > 100:
        raise ValueError("percentage above 100")
    return v


def parse(text: str) -> dict:
    text = text.lstrip("\ufeff")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max((",", ";", "\t"), key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows_in = [r for r in reader]
    head_at = next((i for i, r in enumerate(rows_in) if any(c.strip() for c in r)), None)
    if head_at is None:
        raise ValueError("The file is empty.")
    fields, columns, ignored = [], [], []
    for cell in rows_in[head_at]:
        f = HEADERS.get(norm(cell))
        if f and f not in fields:
            fields.append(f)
            columns.append(cell.strip())
        else:
            fields.append(None)
            if cell.strip():
                ignored.append(cell.strip())
    if "title" not in fields and "planned_date" not in fields:
        raise ValueError("No 'Post' or 'Tarih' column found in the header row.")
    body = [(i + 1, r) for i, r in enumerate(rows_in) if i > head_at and any(c.strip() for c in r)]
    if len(body) > MAX_ROWS:
        raise ValueError(f"Too many rows (limit {MAX_ROWS}).")

    out = []
    for line, cells in body:
        v: dict = {}
        errors: list[str] = []
        warnings: list[str] = []
        extra: list[str] = []
        for field, cell in zip(fields, cells):
            raw = _unguard(cell.strip())
            if not field or raw in ("", "-", "–", "—"):
                continue
            try:
                if field == "planned_date":
                    v[field], t = parse_date(raw)
                    if t:
                        v.setdefault("planned_time", t)
                elif field == "planned_time":
                    v[field] = parse_time(raw)
                elif field == "format":
                    hit = _FORMAT_ALIAS.get(norm(raw))
                    if hit:
                        v[field] = hit
                    else:
                        warnings.append(f"Unknown format '{raw}', kept in notes")
                        extra.append(f"Format: {raw}")
                elif field == "status":
                    key = _STATUS_ALIAS.get(norm(raw), norm(raw))
                    if key not in STATUSES:
                        raise ValueError("unknown status")
                    v[field] = key
                elif field == "ig_url":
                    if not raw.lower().startswith("https://") or len(raw) > 500:
                        raise ValueError("link must start with https://")
                    v[field] = raw
                elif field in INT_FIELDS or field in FLOAT_FIELDS:
                    v[field] = parse_number(field, raw)
                else:
                    limit = {"title": 200, "ext_no": 20, "owner": 60, "traffic_sources": 1000}.get(field, 5000)
                    if len(raw) > limit:
                        raise ValueError(f"longer than {limit} characters")
                    v[field] = raw
            except ValueError as e:
                errors.append(f"{columns_label(fields, columns, field)}: {e} ('{raw[:40]}')")
        if extra:
            v["notes"] = "\n".join(filter(None, [v.get("notes", ""), *extra]))
        if not v.get("title"):
            if v.get("ext_no"):
                v["title"] = f"Post {v['ext_no']}"
            elif v.get("planned_date"):
                v["title"] = f"Post {v['planned_date']}"
            else:
                errors.append("Needs a title or a date")
        out.append({"line": line, "values": v, "errors": errors, "warnings": warnings})
    return {"rows": out, "columns": columns, "ignored": ignored}


def columns_label(fields: list, columns: list, field: str) -> str:
    known = [f for f in fields if f]
    return columns[known.index(field)] if field in known else field


def match(rows: list[dict], existing: list[dict]) -> list[int | None]:
    """Her satır için eşleşen gönderi id'si (yoksa None). Her gönderi en çok bir satırla eşleşir; dosya içi
    satırlar birbiriyle eşleşmez. Sıra: # + gün, # + başlık, gün + başlık, tarihsiz satırda yalnız başlık."""
    def keys(p: dict) -> list[tuple]:
        no, day, title = p.get("ext_no") or "", p.get("planned_date") or "", norm(p.get("title") or "")
        out = []
        if no and day:
            out.append(("no-day", no, day))
        if no and title:
            out.append(("no-title", no, title))
        if day and title:
            out.append(("day-title", day, title))
        if not day and not no and title:
            out.append(("title", title))
        return out

    index: dict[tuple, list[int]] = {}
    for p in sorted(existing, key=lambda x: x["id"]):
        for k in keys(p):
            index.setdefault(k, []).append(p["id"])
    used: set[int] = set()
    result: list[int | None] = [None] * len(rows)
    for kind in ("no-day", "no-title", "day-title", "title"):          # güçlü anahtar önce
        for i, row in enumerate(rows):
            if result[i] is not None or row["errors"]:
                continue
            for k in keys(row["values"]):
                if k[0] != kind:
                    continue
                pid = next((x for x in index.get(k, []) if x not in used), None)
                if pid is not None:
                    result[i] = pid
                    used.add(pid)
    return result
