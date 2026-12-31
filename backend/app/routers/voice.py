"""음성 블랙박스 — 업로드, 조회, 듣기, 다운로드·텍스트 변환 신청과 처리."""
from __future__ import annotations

import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app import access, accounts, config, db
from app.services import voice_records as voice
from app.services.schedules import KST
from app.uploads import read_body

router = APIRouter(prefix="/api/voice")


def _out(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "drive_name"}


@router.get("/device-key")
def device_key(user: access.User):
    return {"key": voice.device_key(user)}


@router.post("")
async def upload(request: Request, user: access.User, recipient_id: UUID, started_at: int, duration: int,
                 institution_id: UUID | None = None):
    """started_at: 녹음 시작 시각(밀리초), duration: 녹음 길이(초)"""
    center = await run_in_threadpool(access.work_center, user, str(institution_id) if institution_id else None)
    recipient = await run_in_threadpool(access.recipient, user, str(recipient_id))
    if recipient.get("institution_id") != center["id"]:
        raise HTTPException(400, "이 센터의 대상자가 아닙니다.")
    try:
        recorded_at = datetime.datetime.fromtimestamp(started_at / 1000, KST)
    except (ValueError, OverflowError, OSError) as e:
        raise HTTPException(400, "녹음 시각이 올바르지 않습니다.") from e
    data, mime = await read_body(request, config.MAX_VOICE_BYTES)
    await run_in_threadpool(voice.upload_recording, {
        "bytes": data, "mime": mime, "recorded_at": recorded_at, "duration": max(1, min(duration, 24 * 3600)),
        "recipient_id": recipient["id"],
    }, user, center)
    return {"file_name": voice.build_file_name(recorded_at, recipient["name"], mime)}


@router.get("")
def search(user: access.User, date_from: datetime.date, date_to: datetime.date, institution_id: UUID | None = None):
    if date_from > date_to:
        raise HTTPException(400, "시작일은 종료일보다 늦을 수 없습니다.")
    rows = voice.search(user, str(institution_id) if institution_id else None, date_from, date_to)
    mine = {} if user["role"] == accounts.SYSADMIN else voice.latest_requests(user)
    centers = {i["id"]: i["name"] for i in db.list_institutions()}
    return [{**_out(r), "institution_name": centers.get(r["institution_id"], "-"),
             "download_request": (mine.get((r["id"], voice.KIND_DOWNLOAD)) or {}).get("status"),
             "transcript_request": (mine.get((r["id"], voice.KIND_TRANSCRIPT)) or {}).get("status")} for r in rows]


class RequestIn(BaseModel):
    file_ids: list[str] = Field(min_length=1, max_length=50)
    kind: Literal["download", "transcript"]


@router.post("/requests")
def create_requests(body: RequestIn, user: access.User):
    # 화면이 보낸 정보가 아니라 저장소의 꼬리표로 권한을 확인한다.
    rows = [voice.row_for_file(i) for i in dict.fromkeys(body.file_ids)]
    if user["role"] == accounts.CENTER_HEAD and any(r["institution_id"] != user.get("institution_id") for r in rows):
        raise PermissionError("우리 센터 녹음만 신청할 수 있습니다.")
    action = voice.request_downloads if body.kind == voice.KIND_DOWNLOAD else voice.request_transcripts
    added = action(user, rows)
    return {"added": added, "skipped": len(rows) - added}


@router.get("/requests")
def list_requests(user: access.Sysadmin):
    staff = {a["id"]: a for a in db.list_accounts()}
    centers = {i["id"]: i["name"] for i in db.list_institutions()}
    return [{**r, "institution_name": centers.get(r.get("institution_id"), "-"),
             "requester_name": (staff.get(r["requested_by"]) or {}).get("name", "-"),
             "requester_role": (staff.get(r["requested_by"]) or {}).get("role"),
             "decided_name": (staff.get(r.get("decided_by")) or {}).get("name", "-")} for r in db.list_voice_requests()]


class DecideIn(BaseModel):
    approve: bool


@router.post("/requests/{request_id}/decide")
def decide(request_id: UUID, body: DecideIn, user: access.Sysadmin):
    voice.decide_request(user, str(request_id), body.approve)
    return {"ok": True}


@router.get("/files/{file_id}/audio")
def audio(file_id: str, user: access.User):
    row = voice.row_for_file(file_id)
    return Response(voice.fetch_audio(user, file_id), media_type=row["mime"])


@router.post("/files/{file_id}/transcript")
def transcript(file_id: str, user: access.Sysadmin):
    row = voice.row_for_file(file_id)
    text, count = voice.masked_transcript(user, row)
    return {"text": text, "masked": count, "file_name": voice.transcript_file_name(row)}
