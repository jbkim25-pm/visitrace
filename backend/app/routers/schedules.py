"""간호일정과 로그인 알림."""
from __future__ import annotations

import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import access, accounts, db
from app.services import schedules as sched

router = APIRouter(prefix="/api/schedules")


class ScheduleIn(BaseModel):
    nurse_id: UUID | None = None
    care_recipient_id: UUID | None = None
    title: str = Field(min_length=1, max_length=100)
    day: datetime.date
    start_time: datetime.time
    end_time: datetime.time
    location: str | None = Field(None, max_length=300)
    memo: str | None = Field(None, max_length=2000)
    alarm_minutes: int | None = None


def _names(user: dict, rows: list[dict], center: str | None) -> list[dict]:
    people = {r["id"]: r["name"] for r in db.list_recipients(center)}
    staff = {user["id"]: user["name"]} if user["role"] == accounts.NURSE else {n["id"]: n["name"] for n in db.list_accounts(center)}
    return [{**r, "nurse_name": staff.get(r["nurse_id"], "-"), "recipient_name": people.get(r.get("care_recipient_id"))} for r in rows]


@router.get("")
def list_schedules(user: access.User, date_from: datetime.date, date_to: datetime.date,
                   institution_id: UUID | None = None, nurse_id: UUID | None = None):
    center = access.scope(user, str(institution_id) if institution_id else None)
    is_nurse = user["role"] == accounts.NURSE
    rows = db.list_schedules(None if is_nurse else center, user["id"] if is_nurse else str(nurse_id) if nurse_id else None,
                             sched.day_start(date_from).isoformat(),
                             sched.day_start(date_to + datetime.timedelta(days=1)).isoformat())
    return _names(user, rows, center)


@router.get("/alarms")
def alarms(user: access.User):
    """로그인 직후 보여줄 알림."""
    if user["role"] == accounts.SYSADMIN:
        return []
    now, is_nurse = sched.now_kst(), user["role"] == accounts.NURSE
    rows = db.list_schedules(None if is_nurse else user["institution_id"], user["id"] if is_nurse else None,
                             (now - datetime.timedelta(minutes=30)).isoformat(), (now + datetime.timedelta(days=2)).isoformat())
    due = [{**{k: v for k, v in s.items() if not k.startswith("_")}, "due": s["_due"]} for s in sched.due_alarms(rows, now)]
    return _names(user, due, user["institution_id"]) if due else []


def _payload(body: ScheduleIn, user: dict) -> dict:
    nurse = user if user["role"] == accounts.NURSE else db.get_account(str(body.nurse_id)) if body.nurse_id else None
    if not nurse or accounts.effective_role(nurse) == accounts.SYSADMIN:
        raise HTTPException(400, "담당 간호사를 선택해주세요.")
    start, end = sched.combine_kst(body.day, body.start_time), sched.combine_kst(body.day, body.end_time)
    if not body.title.strip():
        raise HTTPException(400, "일정 제목을 입력해주세요.")
    if end <= start:
        raise HTTPException(400, "종료 시간은 시작 시간보다 늦어야 합니다.")
    if body.alarm_minutes not in sched.ALARM_MINUTES:
        raise HTTPException(400, "알림 시간을 다시 선택해주세요.")
    payload = {
        "nurse_id": nurse["id"], "institution_id": nurse.get("institution_id"),
        "care_recipient_id": None, "title": body.title.strip(),
        "start_at": start.isoformat(), "end_at": end.isoformat(), "location": (body.location or "").strip() or None,
        "memo": (body.memo or "").strip() or None, "alarm_minutes": body.alarm_minutes,
    }
    if not sched.can_manage(user, payload):
        raise HTTPException(403, "이 간호사의 일정을 관리할 권한이 없습니다.")
    if body.care_recipient_id:
        r = access.recipient(user, str(body.care_recipient_id))
        if r.get("institution_id") != payload["institution_id"]:
            raise HTTPException(400, "담당 간호사와 같은 센터의 대상자를 선택해주세요.")
        payload["care_recipient_id"] = r["id"]
    return payload


def _managed(user: dict, schedule_id: UUID) -> dict:
    s = db.get_schedule(str(schedule_id))
    if not s or not sched.can_manage(user, s):
        raise HTTPException(404, "일정을 찾을 수 없습니다.")
    return s


@router.post("")
def create(body: ScheduleIn, user: access.User):
    return db.create_schedule({**_payload(body, user), "created_by": user["id"]})


@router.patch("/{schedule_id}")
def update(schedule_id: UUID, body: ScheduleIn, user: access.User):
    s = _managed(user, schedule_id)
    return db.update_schedule(s["id"], _payload(body, user))


@router.delete("/{schedule_id}")
def delete(schedule_id: UUID, user: access.User):
    db.delete_schedule(_managed(user, schedule_id)["id"])
    return {"ok": True}
