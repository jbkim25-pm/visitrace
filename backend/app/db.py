"""Supabase DB 접근. 기존 V-Copilot 의 표를 구조 변경 없이 그대로 쓴다.
service_role 키는 이 서버에서만 쓴다. 권한 검사는 routers 가 access.py 로 한다."""
from __future__ import annotations

import threading

import httpx
from postgrest import SyncPostgrestClient

from app import config

_client: SyncPostgrestClient | None = None
_lock = threading.Lock()


def client() -> SyncPostgrestClient:
    global _client
    with _lock:
        if _client is None:
            if not config.SUPABASE_URL or not config.SUPABASE_SERVICE_ROLE_KEY:
                raise RuntimeError("DB 설정(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)이 없습니다.")
            key = config.SUPABASE_SERVICE_ROLE_KEY
            _client = SyncPostgrestClient(
                f"{config.SUPABASE_URL.rstrip('/')}/rest/v1",
                headers={"apikey": key, "Authorization": f"Bearer {key}"},
            )
        return _client


def _t(name: str):
    return client().from_(name)


def _read(build) -> list[dict]:
    """조회는 연결이 끊겨 있었으면 한 번 더 시도한다(쓰기는 중복될 수 있어 다시 하지 않는다)."""
    try:
        return build().execute().data or []
    except httpx.TransportError:
        return build().execute().data or []


def _one(rows: list[dict]) -> dict | None:
    return rows[0] if rows else None


def _get(table: str, id_: str) -> dict | None:
    return _one(_read(lambda: _t(table).select("*").eq("id", id_).limit(1)))


def _insert(table: str, payload: dict) -> dict:
    return _t(table).insert(payload).execute().data[0]


def _update(table: str, id_: str, payload: dict) -> dict | None:
    return _one(_t(table).update(payload).eq("id", id_).execute().data or [])


def _public(row: dict | None) -> dict | None:
    """직원 계정에서 비밀번호 해시를 뺀다."""
    return {k: v for k, v in row.items() if k != "password_hash"} if row else None


# --- 센터 ---
def list_institutions() -> list[dict]:
    return _read(lambda: _t("institutions").select("*").order("name"))


def get_institution(id_: str) -> dict | None:
    return _get("institutions", id_)


def create_institution(payload: dict) -> dict:
    return _insert("institutions", payload)


def update_institution(id_: str, payload: dict) -> dict | None:
    return _update("institutions", id_, payload)


# --- 직원 계정 (nurses 표) ---
def get_account(id_: str) -> dict | None:
    return _public(_get("nurses", id_))


def get_account_with_hash(login_id: str) -> dict | None:
    """로그인 검증 전용."""
    return _one(_read(lambda: _t("nurses").select("*").eq("login_id", login_id).limit(1)))


def list_accounts(institution_id: str | None = None, roles: list[str] | None = None) -> list[dict]:
    def q():
        b = _t("nurses").select("*")
        if institution_id:
            b = b.eq("institution_id", institution_id)
        if roles:
            b = b.in_("role", roles)
        return b.order("name")
    return [_public(r) for r in _read(q)]


def list_nurses(institution_id: str | None = None) -> list[dict]:
    """방문간호를 할 수 있는 직원: 방문간호사 + 센터장"""
    return list_accounts(institution_id, ["nurse", "center_head"])


def create_account(payload: dict) -> dict:
    return _public(_insert("nurses", payload))


def update_account(id_: str, payload: dict) -> dict | None:
    return _public(_update("nurses", id_, payload))


# --- 대상자 ---
def list_recipients(institution_id: str | None = None) -> list[dict]:
    def q():
        b = _t("care_recipients").select("*")
        if institution_id:
            b = b.eq("institution_id", institution_id)
        return b.order("name")
    return _read(q)


def get_recipient(id_: str) -> dict | None:
    return _get("care_recipients", id_)


def create_recipient(payload: dict) -> dict:
    return _insert("care_recipients", payload)


def update_recipient(id_: str, payload: dict) -> dict | None:
    return _update("care_recipients", id_, payload)


# --- 방문 기록 ---
def create_visit(payload: dict) -> dict:
    return _insert("visit_records", payload)


def get_visit(id_: str) -> dict | None:
    return _get("visit_records", id_)


def update_visit(id_: str, payload: dict) -> dict | None:
    return _update("visit_records", id_, payload)


def search_visits(institution_id: str | None = None, nurse_id: str | None = None, date_from: str | None = None,
                  date_to: str | None = None, status: str | None = None, limit: int = 1000) -> list[dict]:
    def q():
        b = _t("visit_records").select("*")
        if institution_id:
            b = b.eq("institution_id", institution_id)
        if nurse_id:
            b = b.eq("nurse_id", nurse_id)
        if date_from:
            b = b.gte("visit_date", date_from)
        if date_to:
            b = b.lte("visit_date", date_to)
        if status:
            b = b.eq("status", status)
        return b.order("visit_date", desc=True).order("created_at", desc=True).limit(limit)
    return _read(q)


def log_field_edits(rows: list[dict]) -> None:
    if rows:
        _t("visit_field_edits").insert(rows).execute()


def list_field_edits(visit_id: str) -> list[dict]:
    return _read(lambda: _t("visit_field_edits").select("*").eq("visit_record_id", visit_id).order("edited_at", desc=True))


def log_email(visit_id: str, sent_to: str, nurse_id: str, subject: str, status: str, error: str | None = None) -> None:
    _insert("email_logs", {"visit_record_id": visit_id, "sent_to": sent_to, "sent_by_nurse_id": nurse_id,
                           "subject": subject, "status": status, "error_message": error})


def list_email_logs(visit_id: str) -> list[dict]:
    return _read(lambda: _t("email_logs").select("*").eq("visit_record_id", visit_id).order("sent_at", desc=True))


def list_terminology() -> list[dict]:
    return _read(lambda: _t("terminology_dictionary").select("*"))


# --- 간호일정 ---
def list_schedules(institution_id: str | None = None, nurse_id: str | None = None,
                   start_from: str | None = None, start_to: str | None = None) -> list[dict]:
    def q():
        b = _t("nurse_schedules").select("*")
        if institution_id:
            b = b.eq("institution_id", institution_id)
        if nurse_id:
            b = b.eq("nurse_id", nurse_id)
        if start_from:
            b = b.gte("start_at", start_from)
        if start_to:
            b = b.lt("start_at", start_to)
        return b.order("start_at").limit(1000)
    return _read(q)


def get_schedule(id_: str) -> dict | None:
    return _get("nurse_schedules", id_)


def create_schedule(payload: dict) -> dict:
    return _insert("nurse_schedules", payload)


def update_schedule(id_: str, payload: dict) -> dict | None:
    return _update("nurse_schedules", id_, payload)


def delete_schedule(id_: str) -> None:
    _t("nurse_schedules").delete().eq("id", id_).execute()


# --- 블랙박스 신청 ---
def list_voice_requests(requested_by: str | None = None) -> list[dict]:
    def q():
        b = _t("voice_download_requests").select("*")
        if requested_by:
            b = b.eq("requested_by", requested_by)
        return b.order("created_at", desc=True).limit(1000)
    return _read(q)


def create_voice_requests(rows: list[dict]) -> None:
    _t("voice_download_requests").insert(rows).execute()


def update_voice_request(id_: str, payload: dict) -> dict | None:
    return _update("voice_download_requests", id_, payload)
