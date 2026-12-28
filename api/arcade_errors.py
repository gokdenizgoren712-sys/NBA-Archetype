# -*- coding: utf-8 -*-
"""Big Games (Kart Düellosu / Franchise / odalar) motor hatalarını API hata gövdesine çevirir.
`detail` motor metniyle AYNEN kalır (franchise/oda hatalarında eski `{code, message}` nesnesi korunur); `code` + `params` eklenir.
Kod yoksa genel `arcade.invalid_request` (istemci detail'i gösterir). Kod sözlüğü: api/error_codes.json."""
from __future__ import annotations

from .errors import ApiError

_GENERIC = "arcade.invalid_request"


def duel_http(e, status: int | None = None) -> ApiError:
    """DuelError / MatchError → ApiError (detail düz metin)."""
    return ApiError(status or getattr(e, "status", 400), getattr(e, "ec", None) or _GENERIC, str(e), getattr(e, "params", None))


def fr_http(e, status: int = 400) -> ApiError:
    """FranchiseError / RoomError → ApiError (detail eski {code,message} nesnesi)."""
    return ApiError(status, getattr(e, "ec", None) or _GENERIC, {"code": e.code, "message": str(e)}, getattr(e, "params", None))
