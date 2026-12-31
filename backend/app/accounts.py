"""역할, 비밀번호 해시, 아이디·비밀번호 규칙. 해시 형식은 기존 V-Copilot 과 같아 지금 비밀번호로 그대로 로그인된다."""
from __future__ import annotations

import hashlib
import hmac
import secrets

SYSADMIN, CENTER_HEAD, NURSE = "sysadmin", "center_head", "nurse"
ALL_ROLES = (NURSE, CENTER_HEAD, SYSADMIN)
MANAGER_ROLES = (SYSADMIN, CENTER_HEAD)
ROLE_LABELS = {NURSE: "방문간호사", CENTER_HEAD: "센터장", SYSADMIN: "시스템관리자", "admin": "관리자"}
_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        algo, iterations, salt_hex, hash_hex = (stored or "").split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# 없는 아이디에도 같은 계산을 해서 응답 시간으로 아이디 존재 여부가 드러나지 않게 한다.
DUMMY_HASH = hash_password(secrets.token_hex(8))


def normalize_login_id(login_id: str | None) -> str:
    return (login_id or "").strip().lower()


def login_id_problem(login_id: str) -> str | None:
    lid = normalize_login_id(login_id)
    if len(lid) < 3:
        return "아이디는 3자 이상이어야 합니다."
    if not all(c.isascii() and (c.isalnum() or c in "._-") for c in lid):
        return "아이디는 영문 소문자, 숫자, 점(.), 밑줄(_), 하이픈(-)만 사용할 수 있습니다."
    return None


def password_problem(password: str) -> str | None:
    if len(password or "") < 8:
        return "비밀번호는 8자 이상이어야 합니다."
    if len(password) > 128:
        return "비밀번호는 128자 이하여야 합니다."
    if not all(c.isascii() and c.isprintable() and c != " " for c in password):
        return "비밀번호는 영문·숫자·기호만 사용할 수 있습니다. (한/영 키가 '영문'인지 확인하세요)"
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "비밀번호는 영문과 숫자를 함께 포함해야 합니다."
    return None


def effective_role(account: dict) -> str:
    """예전 '관리자(admin)' 계정은 소속 센터가 있으면 센터장, 없으면 시스템관리자로 취급한다."""
    role = account.get("role")
    if role == "admin":
        return CENTER_HEAD if account.get("institution_id") else SYSADMIN
    return role
