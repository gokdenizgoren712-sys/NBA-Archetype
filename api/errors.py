# -*- coding: utf-8 -*-
"""Kullanıcıya gösterilen API hataları için sabit `code` (i18n Faz 6, docs/plans/i18n.md).

`api_error(status, code, detail, **params)` bir HTTPException döndürür; gövde:
    {"detail": "<İngilizce metin, AYNEN>", "code": "auth.invalid_credentials", "params": {...}}
`detail` değişmez (RankIt APK ve eski istemciler onu okur). İstemci `code`'u Türkçeye/İngilizceye çevirir, `params` dinamik
kısımları (oyuncu adı, sayı, sezon) taşır. Kod → metin → params listesi: api/error_codes.json (frontend sözlüğü buradan kurulur).
Kapsam dışı: api/rankit*.py, /api/admin/*.
Big Games (düello/franchise/oda) motor hataları: api/arcade_errors.py (kod motorda `ec`/`params` olarak taşınır, detail aynen).
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

NOT_READY = "service.not_ready"      # sözlükte yok: istemci İngilizce `detail`i gösterir


class ApiError(HTTPException):
    """HTTPException + makinece okunur kod ve parametreler."""

    def __init__(self, status_code: int, code: str, detail: Any, params: dict | None = None, headers: dict | None = None):
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.code = code
        self.params = params or {}


def api_error(status: int, code: str, detail: Any, *, headers: dict | None = None, **params: Any) -> ApiError:
    return ApiError(status, code, detail, params, headers)


def install(app: FastAPI) -> None:
    """ApiError ve doğrulama (422) hatalarına `code` ekleyen işleyicileri kaydeder."""

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):          # noqa: ANN202
        body: dict[str, Any] = {"detail": exc.detail, "code": exc.code}
        if exc.params:
            body["params"] = jsonable_encoder(exc.params, custom_encoder={Exception: str})
        return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(body), headers=exc.headers)

    @app.exception_handler(HTTPException)
    async def _plain(request: Request, exc: HTTPException):          # noqa: ANN202
        # Kodsuz 503'ü site "bakım" sayar ve BÜTÜN sayfayı bakım ekranı yapar (frontend/src/lib/maintenance.js). Uçlardan gelen
        # "veri henüz hazır değil" 503'leri bakım değildir: kod alırlar, metin aynen kalır. Gerçek bakım maintenance_gate'ten gelir.
        if exc.status_code == 503 and isinstance(exc.detail, str):
            return JSONResponse(status_code=503, content={"detail": exc.detail, "code": NOT_READY}, headers=exc.headers)
        return await http_exception_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):   # noqa: ANN202
        # Pydantic/FastAPI'nin varsayılan gövdesi ({"detail": [...]}) aynen; yalnız `code` eklenir.
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors()), "code": "validation.invalid_input"})
