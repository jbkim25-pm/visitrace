"""로그인 확인과 권한 검사. 모든 요청은 여기서 서버가 직접 확인한다(화면이 보낸 역할이나 센터를 믿지 않는다)."""
from __future__ import annotations

import threading
import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app import accounts, db, state

COOKIE = "vt_session"
_CACHE_SECONDS = 30
_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def forget(account_id: str) -> None:
    with _cache_lock:
        _cache.pop(account_id, None)


def load_user(account_id: str) -> dict | None:
    with _cache_lock:
        hit = _cache.get(account_id)
        if hit and time.time() - hit[0] < _CACHE_SECONDS:
            return dict(hit[1])
    account = db.get_account(account_id)
    if not account or not account.get("is_active", True):
        return None
    account["role"] = accounts.effective_role(account)
    with _cache_lock:
        _cache[account_id] = (time.time(), account)
    return dict(account)


def token_of(request: Request) -> tuple[str | None, bool]:
    """(토큰, 앱 여부). 웹은 자바스크립트가 읽을 수 없는 쿠키, 앱은 Authorization 헤더."""
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        return header[7:], True
    return request.cookies.get(COOKIE), False


def signed_in(request: Request) -> dict:
    """비밀번호를 아직 바꾸지 않은 계정도 통과한다(내 정보·비밀번호 변경용)."""
    token, is_app = token_of(request)
    account_id = state.session_account(token, is_app) if token else None
    user = load_user(account_id) if account_id else None
    if not user:
        raise HTTPException(401, "로그인이 필요합니다. 다시 로그인해주세요.")
    return user


def current_user(user: Annotated[dict, Depends(signed_in)]) -> dict:
    if user.get("must_change_password"):
        raise HTTPException(403, "먼저 초기 비밀번호를 새 비밀번호로 바꿔주세요.")
    return user


def manager(user: Annotated[dict, Depends(current_user)]) -> dict:
    if user["role"] not in accounts.MANAGER_ROLES:
        raise HTTPException(403, "이 기능을 사용할 권한이 없습니다.")
    return user


def sysadmin(user: Annotated[dict, Depends(current_user)]) -> dict:
    if user["role"] != accounts.SYSADMIN:
        raise HTTPException(403, "시스템관리자만 사용할 수 있습니다.")
    return user


SignedIn = Annotated[dict, Depends(signed_in)]
User = Annotated[dict, Depends(current_user)]
Manager = Annotated[dict, Depends(manager)]
Sysadmin = Annotated[dict, Depends(sysadmin)]


def scope(user: dict, institution_id: str | None) -> str | None:
    """조회 범위 센터. 시스템관리자만 고를 수 있고(None = 전체), 나머지는 언제나 자기 센터."""
    if user["role"] == accounts.SYSADMIN:
        return institution_id or None
    if not user.get("institution_id"):
        raise HTTPException(403, "소속 센터가 지정되지 않은 계정입니다.")
    return user["institution_id"]


def work_center(user: dict, institution_id: str | None) -> dict:
    """기록을 남길 센터."""
    center_id = scope(user, institution_id)
    center = db.get_institution(center_id) if center_id else None
    if not center:
        raise HTTPException(400, "기록을 남길 센터를 먼저 골라주세요.")
    return center


def recipient(user: dict, recipient_id: str) -> dict:
    r = db.get_recipient(recipient_id)
    if not r or (user["role"] != accounts.SYSADMIN and r.get("institution_id") != user.get("institution_id")):
        raise HTTPException(404, "대상자를 찾을 수 없습니다.")
    return r


def visit_to_read(user: dict, visit_id: str) -> dict:
    """작성자 본인, 같은 센터의 센터장, 시스템관리자."""
    v = db.get_visit(visit_id)
    ok = v and (user["role"] == accounts.SYSADMIN or v.get("nurse_id") == user["id"]
                or (user["role"] == accounts.CENTER_HEAD and user.get("institution_id")
                    and v.get("institution_id") == user["institution_id"]))
    if not ok:
        raise HTTPException(404, "기록지를 찾을 수 없습니다.")
    return v


def visit_to_edit(user: dict, visit_id: str) -> dict:
    """수정·발송은 작성자 본인만."""
    v = visit_to_read(user, visit_id)
    if v.get("nurse_id") != user["id"]:
        raise HTTPException(403, "기록지는 작성한 간호사 본인만 수정하고 발송할 수 있습니다.")
    return v
