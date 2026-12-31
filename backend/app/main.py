"""VisiTrace 서버 — API(/api)와 React 화면을 한 주소에서 내보낸다.

실행:  uvicorn app.main:app --app-dir backend --port 8000
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app import config
from app.routers import admin, auth, care, schedules, voice
from app.services.google_auth import GoogleNotConnected
from app.services.pii_masking import MaskingFailed
from app.services.voice_crypto import EncryptionKeyMissing

log = logging.getLogger("visitrace")
docs = {} if not config.IS_PRODUCTION else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="VisiTrace", **docs)

CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.url.path
    is_api = path.startswith("/api/")
    # 다른 사이트가 사용자의 로그인 상태로 몰래 요청하는 것(CSRF)을 막는다. 이 머리글은 우리 화면만 붙일 수 있다.
    if is_api and request.method not in ("GET", "HEAD", "OPTIONS") and "x-visitrace-client" not in request.headers:
        return JSONResponse({"detail": "허용되지 않은 요청입니다."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    if not path.startswith(("/docs", "/redoc")):
        response.headers["Content-Security-Policy"] = CSP
    if config.IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if is_api:
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type", "X-VisiTrace-Client"],
                   expose_headers=["Content-Disposition"])


def _error(status: int):
    async def handler(_: Request, e: Exception):
        return JSONResponse({"detail": str(e)}, status)
    return handler


for exc, status in ((PermissionError, 403), (FileNotFoundError, 404), (MaskingFailed, 502)):
    app.add_exception_handler(exc, _error(status))
for exc in (GoogleNotConnected, EncryptionKeyMissing):
    app.add_exception_handler(exc, _error(503))


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, e: RequestValidationError):
    # 입력값에 환자 정보가 있을 수 있어 값은 돌려주지 않고 항목 이름만 알린다.
    fields = ", ".join(sorted({str(x["loc"][-1]) for x in e.errors()}))
    return JSONResponse({"detail": f"입력한 값을 확인해주세요. ({fields})"}, 422)


@app.exception_handler(Exception)
async def unexpected(_: Request, e: Exception):
    log.error("처리하지 못한 오류: %s", type(e).__name__)
    return JSONResponse({"detail": "처리 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요."}, 500)


@app.get("/api/health")
def health():
    return {"ok": True}


for r in (auth, admin, care, schedules, voice):
    app.include_router(r.router)


@app.get("/{path:path}", include_in_schema=False)
def screen(path: str):
    """빌드된 React 화면. 파일이 아니면 index.html 을 주고 화면 이동은 React 가 처리한다."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "없는 주소입니다."}, 404)
    dist = config.FRONTEND_DIST.resolve()
    target = (dist / path).resolve()
    if path and target.is_relative_to(dist) and target.is_file():
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(target, headers={"Cache-Control": cache})
    index = dist / "index.html"
    if not index.exists():
        return JSONResponse({"detail": "화면이 아직 만들어지지 않았습니다. frontend 폴더에서 npm run build 를 실행하세요."}, 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
