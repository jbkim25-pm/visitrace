"""로그인, 로그아웃, 내 정보."""
from __future__ import annotations

import datetime

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import access, accounts, config, db, state

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    role: str
    login_id: str = Field(max_length=100)
    password: str = Field(max_length=200)


class PasswordIn(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=200)
    license_no: str | None = Field(None, max_length=50)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def me_payload(user: dict) -> dict:
    center = db.get_institution(user["institution_id"]) if user.get("institution_id") else None
    return {
        "user": {k: user.get(k) for k in ("id", "name", "role", "login_id", "email", "phone", "license_no",
                                          "institution_id", "must_change_password")},
        "institution": center,
        "idle_minutes": config.SESSION_IDLE_MINUTES,
    }


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    login_id, ip = accounts.normalize_login_id(body.login_id), client_ip(request)
    if not login_id or not body.password:
        raise HTTPException(400, "아이디와 비밀번호를 입력해주세요.")
    left = state.locked_seconds(login_id, ip)
    if left:
        raise HTTPException(429, f"로그인 시도가 여러 번 실패했습니다. {left}초 후에 다시 시도해주세요.")

    # 계산이 끝나기 전에 먼저 실패로 세어, 동시에 여러 번 시도해도 횟수 제한을 넘지 못하게 한다.
    state.register_failure(login_id, ip)
    account = db.get_account_with_hash(login_id)
    ok = accounts.verify_password(body.password, (account or {}).get("password_hash") or accounts.DUMMY_HASH)
    if not account or not ok or not account.get("is_active", True):
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않거나, 사용이 중지된 계정입니다.")
    role = accounts.effective_role(account)
    if role != body.role:
        raise HTTPException(401, "선택하신 로그인 구분과 계정 권한이 다릅니다. 구분을 다시 선택해주세요.")
    if role != accounts.SYSADMIN and not account.get("institution_id"):
        raise HTTPException(403, "소속 센터가 지정되지 않은 계정입니다. 시스템관리자에게 문의해주세요.")

    state.clear_failures(login_id, ip)
    db.update_account(account["id"], {"last_login_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    access.forget(account["id"])
    is_app = request.headers.get("x-visitrace-client") == "app"
    token = state.create_session(account["id"], is_app)
    account["role"] = role
    payload = me_payload(account)
    if is_app:
        payload["token"] = token
    else:
        response.set_cookie(access.COOKIE, token, httponly=True, samesite="strict", path="/api",
                            secure=config.IS_PRODUCTION, max_age=config.SESSION_MAX_HOURS * 3600)
    return payload


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    token, _ = access.token_of(request)
    if token:
        state.end_session(token)
    response.delete_cookie(access.COOKIE, path="/api")
    return {"ok": True}


@router.get("/auth/me")
def me(user: access.SignedIn):
    return me_payload(user)


@router.post("/auth/password")
def change_password(body: PasswordIn, request: Request, user: access.SignedIn):
    ip = client_ip(request)
    left = state.locked_seconds(user["login_id"], ip)
    if left:
        raise HTTPException(429, f"비밀번호를 여러 번 잘못 입력했습니다. {left}초 후에 다시 시도해주세요.")
    account = db.get_account_with_hash(user["login_id"])
    if not account or not accounts.verify_password(body.current, account.get("password_hash")):
        state.register_failure(user["login_id"], ip)
        raise HTTPException(400, "현재 비밀번호가 올바르지 않습니다.")
    if body.current == body.new:
        raise HTTPException(400, "새 비밀번호는 현재 비밀번호와 달라야 합니다.")
    problem = accounts.password_problem(body.new)
    if problem:
        raise HTTPException(400, problem)
    db.update_account(user["id"], {"password_hash": accounts.hash_password(body.new), "must_change_password": False})
    state.clear_failures(user["login_id"])
    state.end_account_sessions(user["id"], except_token=access.token_of(request)[0])
    access.forget(user["id"])
    return {"ok": True}


@router.patch("/me")
def update_me(body: ProfileIn, user: access.User):
    payload = {k: (v or "").strip() or None for k, v in body.model_dump().items()}
    if not payload["name"]:
        raise HTTPException(400, "이름을 입력해주세요.")
    if user["role"] == accounts.SYSADMIN:
        payload.pop("license_no")
    db.update_account(user["id"], payload)
    access.forget(user["id"])
    return me_payload(access.load_user(user["id"]))
