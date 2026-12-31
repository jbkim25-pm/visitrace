"""
간호일정 서비스 — 시간대(한국시간), 권한, 로그인 알림 대상 고르기.

- 일정 시각은 DB에 timestamptz 로 저장한다. 서버는 UTC 로 돌아갈 수 있으므로
  화면 입력/표시는 항상 한국시간(KST, UTC+9, 서머타임 없음)으로 바꿔서 다룬다.
- 권한: 방문간호사는 자기 일정만, 센터장은 자기 센터 일정 전체, 시스템관리자는 전체.
- 로그인 알림: 알림을 켠 일정 중 아직 지나지 않은(시작 30분 이내 포함) 오늘 일정과,
  알림 시간이 이미 된 일정(예: '하루 전' 알림인 내일 일정)을 보여준다.
"""
from __future__ import annotations

import datetime

from app import accounts

KST = datetime.timezone(datetime.timedelta(hours=9))

ALARM_MINUTES = (None, 0, 10, 30, 60, 1440)


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(KST)


def to_kst(value: str | datetime.datetime | None) -> datetime.datetime | None:
    if not value:
        return None
    if isinstance(value, str):
        value = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=KST)
    return value.astimezone(KST)


def combine_kst(day: datetime.date, time: datetime.time) -> datetime.datetime:
    return datetime.datetime.combine(day, time, tzinfo=KST)


def day_start(day: datetime.date) -> datetime.datetime:
    return combine_kst(day, datetime.time(0, 0))


def can_manage(user: dict, schedule: dict) -> bool:
    role = user.get("role")
    if role == accounts.SYSADMIN:
        return True
    if role == accounts.CENTER_HEAD:
        return bool(user.get("institution_id")) and schedule.get("institution_id") == user.get("institution_id")
    return schedule.get("nurse_id") == user.get("id")


def due_alarms(schedules: list[dict], now: datetime.datetime | None = None) -> list[dict]:
    """로그인 팝업에 보여줄 일정(시작 시각 순). 각 항목에 '_start'(KST)와 '_due'(알림 시간 도달) 를 붙인다."""
    now = now or now_kst()
    out = []
    for s in schedules:
        if s.get("alarm_minutes") is None:
            continue
        start = to_kst(s.get("start_at"))
        if not start or start < now - datetime.timedelta(minutes=30):
            continue
        alarm_at = start - datetime.timedelta(minutes=int(s["alarm_minutes"]))
        due = alarm_at <= now
        if start.date() == now.date() or due:
            out.append({**s, "_start": start, "_due": due})
    return sorted(out, key=lambda s: s["_start"])
