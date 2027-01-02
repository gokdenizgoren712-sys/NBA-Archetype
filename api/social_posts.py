"""Content Studio gönderi takvimi (yalnız admin): ekibin sosyal medya planı ve sonuç rakamları.

  GET    /api/admin/content/posts                 tüm gönderiler + takipçi kaydı
  POST   /api/admin/content/posts                 ekle
  PUT    /api/admin/content/posts/{id}            düzenle (gövdede version; başkası araya girdiyse 409 + güncel kayıt)
  DELETE /api/admin/content/posts/{id}?version=   sil (aynı çakışma kuralı)
  POST   /api/admin/content/posts/import          CSV (dry_run=true → yalnız önizleme)
  PUT    /api/admin/content/followers             {day, followers}   DELETE /followers/{day}

Sonuç alanları boşsa NULL kalır (0 değil). Dış istek yok; Instagram'a hiçbir şey gönderilmez.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.content import posts_csv as pc

from .auth import require_admin
from .db import get_conn

router = APIRouter(prefix="/api/admin/content", tags=["admin"])

_TEXT_DEFAULTS = ("ext_no", "caption", "format", "owner", "ig_url", "link_tab", "link_table", "link_period",
                  "link_player", "notes", "traffic_sources")
_FIELDS = ("status", "planned_date", "planned_time", "title", *_TEXT_DEFAULTS, *pc.INT_FIELDS, *pc.FLOAT_FIELDS)
_MAX_INT = 10**12


class Post(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, allow_inf_nan=False)

    status: Literal["idea", "draft", "ready", "posted"] = "idea"
    ext_no: str = Field("", max_length=20)
    planned_date: Optional[str] = None
    planned_time: Optional[str] = None
    title: str = Field(..., min_length=1, max_length=200)
    caption: str = Field("", max_length=5000)
    format: Literal["", "Reels", "Carousel", "Single image", "Story"] = ""
    owner: str = Field("", max_length=60)
    ig_url: str = Field("", max_length=500)
    link_tab: str = Field("", max_length=20)
    link_table: str = Field("", max_length=40)
    link_period: str = Field("", max_length=20)
    link_player: str = Field("", max_length=100)
    notes: str = Field("", max_length=5000)
    duration_s: Optional[float] = Field(None, ge=0, le=_MAX_INT)
    viewers: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    non_follower_pct: Optional[float] = Field(None, ge=0, le=100)
    engagement_pct: Optional[float] = Field(None, ge=0, le=10000)
    sends: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    skip_pct: Optional[float] = Field(None, ge=0, le=10000)
    avg_watch_s: Optional[float] = Field(None, ge=0, le=_MAX_INT)
    likes: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    comments: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    saves: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    profile_visits: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    follows: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    views: Optional[int] = Field(None, ge=0, le=_MAX_INT)
    traffic_sources: str = Field("", max_length=1000)

    @field_validator("planned_date")
    @classmethod
    def _day(cls, v):
        if not v:
            return None
        if len(v) != 10:
            raise ValueError("date must be YYYY-MM-DD")
        date.fromisoformat(v)
        return v

    @field_validator("planned_time")
    @classmethod
    def _time(cls, v):
        return pc.parse_time(v) if v else None

    @field_validator("ig_url")
    @classmethod
    def _https(cls, v):
        if v and (not v.lower().startswith("https://") or len(v) <= 8 or any(c.isspace() for c in v)):
            raise ValueError("link must start with https://")
        return v


class PostUpdate(Post):
    version: int


class ImportBody(BaseModel):
    csv: str = Field(..., min_length=1, max_length=1_000_000)
    dry_run: bool = True


class FollowerBody(BaseModel):
    day: str
    followers: int = Field(..., ge=0, le=_MAX_INT)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _who(conn, user: dict) -> str:
    row = conn.execute("SELECT username FROM users WHERE id=?", (int(user["sub"]),)).fetchone()
    return row["username"] if row else ""


def _get(conn, post_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM social_posts WHERE id=?", (post_id,)).fetchone()
    return dict(row) if row else None


def _insert(conn, values: dict, who: str) -> int:
    now = _now()
    cols = [*_FIELDS, "created_at", "updated_at", "updated_by"]
    data = [*(values[f] for f in _FIELDS), now, now, who]
    cur = conn.execute(f"INSERT INTO social_posts ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", data)
    return cur.lastrowid


def _update(conn, post_id: int, values: dict, version: int, who: str) -> bool:
    """Yalnız sürüm tutuyorsa yazar (tek SQL: araya giren yazma ezilemez)."""
    sets = ",".join(f"{f}=?" for f in _FIELDS)
    cur = conn.execute(f"UPDATE social_posts SET {sets}, version=version+1, updated_at=?, updated_by=? "
                       "WHERE id=? AND version=?", [*(values[f] for f in _FIELDS), _now(), who, post_id, version])
    return cur.rowcount == 1


def _conflict(current: dict) -> JSONResponse:
    return JSONResponse(status_code=409, content={
        "detail": "This post was changed by someone else. Your edit was not saved.", "current": current})


@router.get("/posts")
def list_posts(user=Depends(require_admin)):
    with get_conn() as conn:
        posts = [dict(r) for r in conn.execute(
            "SELECT * FROM social_posts ORDER BY planned_date IS NULL DESC, planned_date DESC, "
            "planned_time DESC, id DESC").fetchall()]
        followers = [dict(r) for r in conn.execute("SELECT day, followers FROM social_followers ORDER BY day DESC").fetchall()]
    return {"posts": posts, "followers": followers}


@router.post("/posts", status_code=201)
def create_post(body: Post, user=Depends(require_admin)):
    with get_conn() as conn:
        pid = _insert(conn, body.model_dump(), _who(conn, user))
        return _get(conn, pid)


@router.put("/posts/{post_id}")
def update_post(post_id: int, body: PostUpdate, user=Depends(require_admin)):
    with get_conn() as conn:
        ok = _update(conn, post_id, body.model_dump(), body.version, _who(conn, user))
        current = _get(conn, post_id)
    if current is None:
        raise HTTPException(404, "This post was deleted by someone else.")
    return current if ok else _conflict(current)


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, version: int, user=Depends(require_admin)):
    with get_conn() as conn:
        ok = conn.execute("DELETE FROM social_posts WHERE id=? AND version=?", (post_id, version)).rowcount == 1
        current = None if ok else _get(conn, post_id)
    if ok:
        return {"ok": True}
    if current is None:
        raise HTTPException(404, "This post was already deleted.")
    return _conflict(current)


def _merged(current: dict | None, values: dict, extra: list[str]) -> tuple[dict, list[str]]:
    """CSV'deki dolu hücreler mevcut kaydın üstüne; boş hücre hiçbir şeyi silmez. → (tam kayıt, değişen alanlar)."""
    base = {f: current[f] for f in _FIELDS} if current else {}
    values = dict(values)
    if extra:                                   # mevcut (ya da CSV'deki) notun sonuna, yalnız yoksa
        notes = values.get("notes") or base.get("notes") or ""
        have = notes.splitlines()
        values["notes"] = "\n".join(filter(None, [notes, *(x for x in extra if x not in have)]))
    if not current and not values.get("title"):
        values["title"] = pc.default_title(values)
    changed = [f for f, v in values.items() if base.get(f) != v]
    merged = {**base, **values}
    if not current and "status" not in values:
        merged["status"] = "posted" if any(values.get(f) is not None for f in pc.RESULT_FIELDS) else "idea"
    return Post(**merged).model_dump(), changed


def _report(parsed: dict, dry_run: bool, items: list[dict]) -> dict:
    counts = {k: sum(1 for i in items if i["action"] == k) for k in ("new", "update", "same", "error")}
    return {"kind": parsed["kind"], "dry_run": dry_run, "counts": counts, "rows": items,
            "columns": parsed["columns"], "ignored": parsed["ignored"]}


def _import_followers(parsed: dict, dry_run: bool) -> dict:
    items = []
    with get_conn() as conn:
        if not dry_run:
            conn.execute("BEGIN IMMEDIATE")
        have = {r["day"]: r["followers"] for r in conn.execute("SELECT day, followers FROM social_followers").fetchall()}
        for row in parsed["rows"]:
            action = "error"
            if not row["errors"]:
                day, n = row["values"]["planned_date"], row["values"]["followers"]
                action = "new" if day not in have else ("same" if have[day] == n else "update")
                have[day] = n
                if not dry_run and action != "same":
                    conn.execute("INSERT INTO social_followers (day, followers) VALUES (?,?) "
                                 "ON CONFLICT(day) DO UPDATE SET followers=excluded.followers", (day, n))
            items.append({"line": row["line"], "values": row["values"], "errors": row["errors"],
                          "warnings": [], "action": action, "changed": [], "id": None})
    return _report(parsed, dry_run, items)


@router.post("/posts/import")
def import_posts(body: ImportBody, user=Depends(require_admin)):
    try:
        parsed = pc.parse(body.csv)
    except (ValueError, pc.csv.Error) as e:
        raise HTTPException(422, str(e))
    if parsed["kind"] == "followers":
        return _import_followers(parsed, body.dry_run)
    with get_conn() as conn:
        if not body.dry_run:
            conn.execute("BEGIN IMMEDIATE")          # eşleştirme ile yazma arasında başka yazan olmasın
        existing = [dict(r) for r in conn.execute("SELECT * FROM social_posts").fetchall()]
        by_id = {p["id"]: p for p in existing}
        who = _who(conn, user)
        items = []
        for row, pid in zip(parsed["rows"], pc.match(parsed["rows"], existing)):
            item = {"line": row["line"], "values": row["values"], "errors": row["errors"],
                    "warnings": row["warnings"], "action": "error", "changed": [], "id": pid}
            if not row["errors"]:
                try:
                    full, changed = _merged(by_id.get(pid), row["values"], row["extra"])
                except ValueError as e:
                    item["errors"] = [str(e)]
                else:
                    item["action"] = "new" if pid is None else ("update" if changed else "same")
                    item["changed"] = changed if pid is not None else []
                    if not body.dry_run and item["action"] == "new":
                        item["id"] = _insert(conn, full, who)
                    elif not body.dry_run and item["action"] == "update":
                        _update(conn, pid, full, by_id[pid]["version"], who)
            items.append(item)
    return _report(parsed, body.dry_run, items)


@router.put("/followers")
def set_followers(body: FollowerBody, user=Depends(require_admin)):
    try:
        if len(body.day) != 10:
            raise ValueError
        date.fromisoformat(body.day)
    except ValueError:
        raise HTTPException(422, "day must be YYYY-MM-DD")
    with get_conn() as conn:
        conn.execute("INSERT INTO social_followers (day, followers) VALUES (?,?) "
                     "ON CONFLICT(day) DO UPDATE SET followers=excluded.followers", (body.day, body.followers))
    return {"ok": True}


@router.delete("/followers/{day}")
def delete_followers(day: str, user=Depends(require_admin)):
    with get_conn() as conn:
        conn.execute("DELETE FROM social_followers WHERE day=?", (day,))
    return {"ok": True}
