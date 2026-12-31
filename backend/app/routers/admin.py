"""센터, 계정 발급·관리, 간호사 목록."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import access, accounts, db, state

router = APIRouter(prefix="/api")


class CenterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    institution_code: str | None = Field(None, max_length=50)
    address: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=30)
    manager_name: str | None = Field(None, max_length=50)
    manager_email: str | None = Field(None, max_length=200)

    def clean(self) -> dict:
        data = {k: (v or "").strip() or None for k, v in self.model_dump().items()}
        if not data["name"]:
            raise HTTPException(400, "센터명을 입력해주세요.")
        if data["manager_email"] and ("@" not in data["manager_email"] or any(c in data["manager_email"] for c in " ,;\r\n")):
            raise HTTPException(400, "기록지 수신 이메일은 주소 하나만 정확히 입력해주세요.")
        return data


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    role: str
    institution_id: UUID | None = None
    login_id: str | None = Field(None, max_length=50)
    password: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=200)
    license_no: str | None = Field(None, max_length=50)
    is_active: bool = True


@router.get("/institutions")
def institutions(user: access.User):
    if user["role"] == accounts.SYSADMIN:
        return db.list_institutions()
    center = db.get_institution(user["institution_id"]) if user.get("institution_id") else None
    return [center] if center else []


def _check_duplicate(data: dict, own_id: str | None = None) -> None:
    for i in db.list_institutions():
        if i["id"] == own_id:
            continue
        if i["name"].strip() == data["name"]:
            raise HTTPException(409, f"'{data['name']}' 센터는 이미 등록되어 있습니다.")
        if data["institution_code"] and i.get("institution_code") == data["institution_code"]:
            raise HTTPException(409, "이 장기요양기관기호는 이미 다른 센터에 등록되어 있습니다.")


@router.post("/institutions")
def create_institution(body: CenterIn, user: access.Sysadmin):
    data = body.clean()
    _check_duplicate(data)
    return db.create_institution(data)


@router.patch("/institutions/{center_id}")
def update_institution(center_id: UUID, body: CenterIn, user: access.Manager):
    """센터장은 자기 센터만, 시스템관리자는 모든 센터."""
    if user["role"] != accounts.SYSADMIN and str(center_id) != user.get("institution_id"):
        raise HTTPException(403, "우리 센터 정보만 수정할 수 있습니다.")
    data = body.clean()
    _check_duplicate(data, str(center_id))
    updated = db.update_institution(str(center_id), data)
    if not updated:
        raise HTTPException(404, "센터를 찾을 수 없습니다.")
    return updated


@router.get("/nurses")
def nurses(user: access.Manager, institution_id: UUID | None = None):
    center = access.scope(user, str(institution_id) if institution_id else None)
    keep = ("id", "name", "role", "institution_id", "login_id", "email", "is_active", "last_login_at")
    return [{k: n.get(k) for k in keep} for n in db.list_nurses(center)]


@router.get("/accounts")
def list_accounts(user: access.Sysadmin):
    return [{**a, "role": accounts.effective_role(a)} for a in db.list_accounts()]


def _account_payload(body: AccountIn) -> dict:
    data = {k: (v or "").strip() or None for k, v in body.model_dump(include={"name", "phone", "email", "license_no"}).items()}
    login_id = accounts.normalize_login_id(body.login_id) or None
    problem = (
        "이름을 입력해주세요." if not data["name"]
        else "구분을 다시 선택해주세요." if body.role not in accounts.ALL_ROLES
        else (accounts.login_id_problem(login_id) if login_id else None)
        or (accounts.password_problem(body.password) if body.password else None)
        or ("비밀번호를 지정하려면 아이디도 입력해주세요." if body.password and not login_id else None)
        or ("방문간호사·센터장은 소속 센터가 필요합니다."
            if body.role != accounts.SYSADMIN and not body.institution_id else None)
    )
    if problem:
        raise HTTPException(400, problem)
    return {**data, "role": body.role, "login_id": login_id, "is_active": body.is_active,
            "institution_id": str(body.institution_id) if body.institution_id else None}


def _save(action):
    try:
        return action()
    except Exception as e:
        if "idx_nurses_login_id" in str(e) or "duplicate key" in str(e):
            raise HTTPException(409, "이미 사용 중인 아이디입니다.") from e
        raise


@router.post("/accounts")
def create_account(body: AccountIn, user: access.Sysadmin):
    payload = _account_payload(body)
    if not payload["login_id"] or not body.password:
        raise HTTPException(400, "아이디와 초기 비밀번호를 입력해주세요.")
    payload.update(password_hash=accounts.hash_password(body.password), must_change_password=True, is_active=True)
    return _save(lambda: db.create_account(payload))


@router.patch("/accounts/{account_id}")
def update_account(account_id: UUID, body: AccountIn, user: access.Sysadmin):
    target = db.get_account(str(account_id))
    if not target:
        raise HTTPException(404, "계정을 찾을 수 없습니다.")
    is_self = target["id"] == user["id"]
    if is_self:   # 자기 권한을 스스로 없애 아무도 관리할 수 없게 되는 일을 막는다
        body.role, body.is_active = user["role"], True
    payload = _account_payload(body)
    if payload["login_id"] and not target.get("login_id") and not body.password:
        raise HTTPException(400, "아이디를 지정하려면 초기 비밀번호도 입력해주세요.")
    if target.get("login_id") and not payload["login_id"]:
        raise HTTPException(400, "아이디를 입력해주세요. 로그인을 막으려면 '로그인 허용'을 끄세요.")
    if body.password:
        payload.update(password_hash=accounts.hash_password(body.password), must_change_password=not is_self)
    updated = _save(lambda: db.update_account(target["id"], payload))
    access.forget(target["id"])
    if not is_self and (body.password or not payload["is_active"] or payload["role"] != accounts.effective_role(target)
                        or payload["institution_id"] != target.get("institution_id")):
        state.end_account_sessions(target["id"])
    if body.password and payload["login_id"]:
        state.clear_failures(payload["login_id"])
    return updated
