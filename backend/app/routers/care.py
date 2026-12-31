"""대상자, 구술 음성 변환, 기록지 작성·검토·PDF·메일 발송·센터 확인."""
from __future__ import annotations

import datetime
import logging
import threading
from decimal import Decimal
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import access, accounts, config, db
from app.schemas import HEALTH_MANAGEMENT_ITEMS, NURSING_MANAGEMENT_ITEMS, CareItem
from app.services import email_service, filename_utils, gpt_mapping_service, pdf_service, stt_service, terminology
from app.services.google_auth import GoogleNotConnected
from app.uploads import read_body

router = APIRouter(prefix="/api")
log = logging.getLogger("visitrace")
GRADES = ("1등급", "2등급", "3등급", "4등급", "5등급", "인지지원등급")


# ----------------------------------------------------------------------
# 대상자
# ----------------------------------------------------------------------
class RecipientIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    birth_date: datetime.date | None = None
    ltci_grade: str | None = None
    ltci_number: str | None = Field(None, max_length=50)
    doctor_order_hospital: str | None = Field(None, max_length=100)
    doctor_order_issue_date: datetime.date | None = None
    doctor_order_valid_until: datetime.date | None = None
    doctor_order_license_no: str | None = Field(None, max_length=50)
    visits_per_week: int | None = Field(None, ge=0, le=14)

    def clean(self) -> dict:
        data = self.model_dump(mode="json")
        data = {k: (v.strip() or None if isinstance(v, str) else v) for k, v in data.items()}
        if not data["name"]:
            raise HTTPException(400, "수급자 성명을 입력해주세요.")
        if data["ltci_grade"] and data["ltci_grade"] not in GRADES:
            raise HTTPException(400, "장기요양등급을 다시 선택해주세요.")
        data["visits_per_week"] = data["visits_per_week"] or None
        return data


@router.get("/recipients")
def recipients(user: access.User, institution_id: UUID | None = None):
    return db.list_recipients(access.scope(user, str(institution_id) if institution_id else None))


@router.post("/recipients")
def create_recipient(body: RecipientIn, user: access.User, institution_id: UUID | None = None):
    center = access.work_center(user, str(institution_id) if institution_id else None)
    return db.create_recipient({**body.clean(), "institution_id": center["id"]})


@router.patch("/recipients/{recipient_id}")
def update_recipient(recipient_id: UUID, body: RecipientIn, user: access.User):
    r = access.recipient(user, str(recipient_id))
    return db.update_recipient(r["id"], body.clean())


# ----------------------------------------------------------------------
# 구술 → 텍스트 → 기록지 초안
# ----------------------------------------------------------------------
@router.post("/stt")
async def speech_to_text(request: Request, user: access.User):
    from starlette.concurrency import run_in_threadpool

    audio, mime = await read_body(request, config.MAX_STT_BYTES)
    ext = {"audio/mp4": "m4a", "audio/ogg": "ogg", "audio/wav": "wav"}.get(mime, "webm")
    try:
        text = await run_in_threadpool(stt_service.transcribe_audio, audio, f"recording.{ext}")
    except Exception as e:
        log.warning("음성 변환 실패: %s", type(e).__name__)
        raise HTTPException(502, "텍스트 변환에 실패했습니다. 녹음은 남아 있으니 잠시 후 다시 눌러주세요.") from e
    return {"text": text}


class DraftIn(BaseModel):
    recipient_id: UUID
    institution_id: UUID | None = None
    visit_date: datetime.date
    start_time: datetime.time
    end_time: datetime.time
    transcript: str = Field(min_length=1, max_length=20000)


def _minutes(start: datetime.time, end: datetime.time) -> int | None:
    m = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    return m if m > 0 else None


def _in(value, low, high):
    """서식에 적을 수 없는 범위의 값(잘못 알아들은 숫자)은 비워 두고 간호사가 직접 적게 한다."""
    return value if value is not None and low <= value <= high else None


@router.post("/visits/draft")
def create_draft(body: DraftIn, user: access.User):
    center = access.work_center(user, str(body.institution_id) if body.institution_id else None)
    recipient = access.recipient(user, str(body.recipient_id))
    if recipient.get("institution_id") != center["id"]:
        raise HTTPException(400, "이 센터의 대상자가 아닙니다.")
    if not body.transcript.strip():
        raise HTTPException(400, "구술 텍스트가 비어 있습니다. 녹음하거나 직접 입력해주세요.")
    try:
        form = gpt_mapping_service.map_transcript_to_form(body.transcript)
    except Exception as e:
        log.warning("초안 작성 실패: %s", type(e).__name__)
        raise HTTPException(502, "AI가 초안을 만들지 못했습니다. 입력한 내용은 그대로 있으니 잠시 후 다시 눌러주세요.") from e
    raw = form.model_dump()
    health, extra1 = gpt_mapping_service.normalize_items(raw["health_management"], HEALTH_MANAGEMENT_ITEMS)
    nursing, extra2 = gpt_mapping_service.normalize_items(raw["nursing_management"], NURSING_MANAGEMENT_ITEMS)
    notes = "\n".join(x for x in [form.special_notes, *extra1, *extra2] if x) or None
    visit = db.create_visit({
        "care_recipient_id": recipient["id"], "nurse_id": user["id"], "institution_id": center["id"],
        "visit_date": body.visit_date.isoformat(),
        "start_time": body.start_time.isoformat(), "end_time": body.end_time.isoformat(),
        "total_minutes": _minutes(body.start_time, body.end_time),
        "bp_systolic": _in(form.bp_systolic, 1, 300), "bp_diastolic": _in(form.bp_diastolic, 1, 200),
        "pulse": _in(form.pulse, 1, 250), "respiration": _in(form.respiration, 1, 100),
        "temperature": _in(form.temperature, 25, 45),
        "health_management": health, "nursing_management": nursing, "special_notes": notes,
        "raw_transcript": body.transcript, "ai_mapped_json": raw,
        "ai_confidence": _in(form.overall_confidence, 0, 100), "status": "draft",
    })
    return {"id": visit["id"]}


# ----------------------------------------------------------------------
# 조회
# ----------------------------------------------------------------------
_LIST_FIELDS = ("id", "visit_date", "start_time", "end_time", "total_minutes", "status", "ai_confidence",
                "admin_reviewed", "admin_comment", "nurse_id", "care_recipient_id", "institution_id")


@router.get("/visits")
def visits(user: access.User, date_from: datetime.date, date_to: datetime.date, mine: bool = False,
           institution_id: UUID | None = None, nurse_id: UUID | None = None, status: str | None = None):
    """mine=true 는 내가 쓴 기록지. 아니면 센터장은 우리 센터, 시스템관리자는 전체 또는 고른 센터."""
    if mine or user["role"] == accounts.NURSE:
        center, writer = None, user["id"]
    else:
        center = access.scope(user, str(institution_id) if institution_id else None)
        writer = str(nurse_id) if nurse_id else None
    if status not in (None, "draft", "signed", "sent"):
        raise HTTPException(400, "작성 상태를 다시 선택해주세요.")
    rows = db.search_visits(center, writer, date_from.isoformat(), date_to.isoformat(), status)
    wide = user["role"] == accounts.SYSADMIN
    names_of = None if wide else user.get("institution_id")
    people = {r["id"]: r["name"] for r in db.list_recipients(names_of)}
    staff = {a["id"]: a["name"] for a in db.list_accounts(names_of)}
    return [{**{k: r.get(k) for k in _LIST_FIELDS}, "recipient_name": people.get(r["care_recipient_id"], "-"),
             "nurse_name": staff.get(r.get("nurse_id"), "-")} for r in rows]


def _related(visit: dict) -> tuple[dict, dict, dict]:
    recipient = db.get_recipient(visit["care_recipient_id"]) or {}
    nurse = (db.get_account(visit["nurse_id"]) if visit.get("nurse_id") else None) or {}
    center = (db.get_institution(visit["institution_id"]) if visit.get("institution_id") else None) or {}
    return recipient, nurse, center


def _send_to(center: dict) -> str:
    return center.get("manager_email") or config.DEFAULT_INSTITUTION_MANAGER_EMAIL


@router.get("/visits/{visit_id}")
def visit_detail(visit_id: UUID, user: access.User):
    visit = access.visit_to_read(user, str(visit_id))
    recipient, nurse, center = _related(visit)
    terms = (visit.get("ai_mapped_json") or {}).get("low_confidence_terms") or []
    editable = visit.get("nurse_id") == user["id"]
    return {
        "visit": visit, "recipient": recipient, "nurse": {"id": nurse.get("id"), "name": nurse.get("name")},
        "institution": {"id": center.get("id"), "name": center.get("name")}, "editable": editable,
        "send_to": email_service.mask_email(_send_to(center)),
        "default_file_name": filename_utils.build_default_filename(visit["visit_date"], recipient.get("name") or ""),
        "uncertain": [{"term": t, "candidates": terminology.get_term_candidates(t)} for t in terms if t] if editable else [],
    }


@router.get("/visits/{visit_id}/audit")
def visit_audit(visit_id: UUID, user: access.Manager):
    visit = access.visit_to_read(user, str(visit_id))
    emails = [{**e, "sent_to": email_service.mask_email(e.get("sent_to"))} for e in db.list_email_logs(visit["id"])]
    return {"emails": emails, "edits": db.list_field_edits(visit["id"])}


# ----------------------------------------------------------------------
# 수정 · PDF · 발송
# ----------------------------------------------------------------------
class VisitIn(BaseModel):
    bp_systolic: int | None = Field(None, ge=0, le=300)
    bp_diastolic: int | None = Field(None, ge=0, le=200)
    pulse: int | None = Field(None, ge=0, le=250)
    respiration: int | None = Field(None, ge=0, le=100)
    temperature: float | None = Field(None, ge=0, le=45)
    health_management: list[CareItem] = Field(max_length=20)
    nursing_management: list[CareItem] = Field(max_length=20)
    special_notes: str | None = Field(None, max_length=10000)
    nurse_signed: bool = False
    recipient_signed: bool = False
    recipient_signed_by: str | None = Field(None, max_length=30)
    recipient_sign_note: str | None = Field(None, max_length=500)
    file_name: str | None = Field(None, max_length=150)


_EDIT_FIELDS = ("bp_systolic", "bp_diastolic", "pulse", "respiration", "temperature", "special_notes")


def _payload(body: VisitIn, visit: dict, recipient: dict) -> dict:
    data = body.model_dump()
    for f in ("bp_systolic", "bp_diastolic", "pulse", "respiration", "temperature"):
        data[f] = data[f] or None
    for f in ("special_notes", "recipient_signed_by", "recipient_sign_note"):
        data[f] = (data[f] or "").strip() or None
    if data["recipient_signed"]:
        data["recipient_sign_note"] = None
    for f, fixed in (("health_management", HEALTH_MANAGEMENT_ITEMS), ("nursing_management", NURSING_MANAGEMENT_ITEMS)):
        by_name = {it["item"]: it for it in data[f]}
        data[f] = [{"item": n, "checked": bool(by_name.get(n, {}).get("checked")),
                    "minutes": by_name.get(n, {}).get("minutes") or None,
                    "detail": (by_name.get(n, {}).get("detail") or "").strip() or None} for n in fixed]
    name = filename_utils.sanitize_filename_part(body.file_name or "") if (body.file_name or "").strip() else \
        filename_utils.build_default_filename(visit["visit_date"], recipient.get("name") or "")
    data["file_name"] = filename_utils.ensure_extension(name)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data["nurse_signed_at"] = (visit.get("nurse_signed_at") or now) if data["nurse_signed"] else None
    data["status"] = "signed" if data["nurse_signed"] and data["recipient_signed"] else "draft"
    return data


def _same(a, b) -> bool:
    if isinstance(a, (int, float, Decimal)) and isinstance(b, (int, float, Decimal)):
        return float(a) == float(b)
    return (a or None) == (b or None)


def _save(body: VisitIn, visit: dict, recipient: dict) -> dict:
    data = _payload(body, visit, recipient)
    ai = visit.get("ai_mapped_json") or {}
    # 이번에 실제로 바뀐 항목만 남긴다(저장할 때마다 같은 이력이 쌓이지 않게).
    edits = [{"visit_record_id": visit["id"], "field_name": f, "edited_by": "nurse",
              "ai_value": None if ai.get(f) is None else str(ai[f]),
              "nurse_value": None if data[f] is None else str(data[f])}
             for f in _EDIT_FIELDS if not _same(visit.get(f), data[f])]
    saved = db.update_visit(visit["id"], data)
    db.log_field_edits(edits)
    return saved


@router.put("/visits/{visit_id}")
def save_visit(visit_id: UUID, body: VisitIn, user: access.User):
    visit = access.visit_to_edit(user, str(visit_id))
    return _save(body, visit, _related(visit)[0])


def _pdf_response(name: str, pdf: bytes) -> Response:
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.get("/visits/{visit_id}/pdf")
def saved_pdf(visit_id: UUID, user: access.User):
    """저장된 내용으로 만든 PDF."""
    visit = access.visit_to_read(user, str(visit_id))
    recipient, nurse, center = _related(visit)
    name = visit.get("file_name") or filename_utils.build_default_filename(visit["visit_date"], recipient.get("name") or "")
    return _pdf_response(filename_utils.ensure_extension(name), pdf_service.generate_visit_pdf(visit, recipient, center, nurse))


@router.post("/visits/{visit_id}/pdf")
def preview_pdf(visit_id: UUID, body: VisitIn, user: access.User):
    """화면에서 고치고 있는 내용으로 만든 PDF(저장하지 않는다)."""
    visit = access.visit_to_edit(user, str(visit_id))
    recipient, nurse, center = _related(visit)
    data = _payload(body, visit, recipient)
    return _pdf_response(data["file_name"], pdf_service.generate_visit_pdf({**visit, **data}, recipient, center, nurse))


_sending: set[str] = set()
_sending_lock = threading.Lock()


@router.post("/visits/{visit_id}/send")
def send_visit(visit_id: UUID, body: VisitIn, user: access.User):
    visit = access.visit_to_edit(user, str(visit_id))
    recipient, nurse, center = _related(visit)
    to = _send_to(center)
    if not to:
        raise HTTPException(400, "센터 관리자 이메일이 등록되어 있지 않습니다. 센터장에게 등록을 요청해주세요.")
    with _sending_lock:
        if visit["id"] in _sending:
            raise HTTPException(409, "이미 발송하고 있습니다. 잠시만 기다려주세요.")
        _sending.add(visit["id"])
    try:
        saved = _save(body, visit, recipient)
        subject = email_service.default_subject(recipient["name"], str(saved["visit_date"]))
        try:
            pdf = pdf_service.generate_visit_pdf(saved, recipient, center, nurse)
            email_service.send_pdf(to, subject, email_service.default_body(nurse["name"], recipient["name"], str(saved["visit_date"])),
                                   saved["file_name"], pdf)
        except Exception as e:
            log.warning("메일 발송 실패: %s", type(e).__name__)
            db.log_email(visit["id"], to, user["id"], "발송 실패", "failed", str(e)[:500])
            reason = f"{e} 시스템관리자에게 알려주세요." if isinstance(e, GoogleNotConnected) else "잠시 후 다시 눌러주세요."
            raise HTTPException(502, f"메일을 보내지 못했습니다. 작성한 내용은 저장되었습니다. {reason}") from e
        warning = None
        try:
            db.update_visit(visit["id"], {"status": "sent"})
            db.log_email(visit["id"], to, user["id"], subject, "success")
        except Exception:   # 메일은 이미 나갔으므로 실패로 알리면 두 번 보내게 된다
            log.exception("발송 상태 기록 실패")
            warning = "메일은 발송했지만 발송 상태를 기록하지 못했습니다. 다시 보내지 마세요."
        return {"sent_to": email_service.mask_email(to), "file_name": saved["file_name"], "warning": warning}
    finally:
        with _sending_lock:
            _sending.discard(visit["id"])


# ----------------------------------------------------------------------
# 센터 확인
# ----------------------------------------------------------------------
class ReviewIn(BaseModel):
    reviewed: bool
    comment: Annotated[str | None, Field(max_length=2000)] = None


@router.post("/visits/{visit_id}/review")
def review_visit(visit_id: UUID, body: ReviewIn, user: access.Manager):
    visit = access.visit_to_read(user, str(visit_id))
    payload = {"admin_reviewed": body.reviewed, "admin_comment": (body.comment or "").strip() or None}
    if body.reviewed and not visit.get("admin_reviewed"):
        payload.update(admin_reviewed_by=user["id"], admin_reviewed_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    if not body.reviewed:
        payload.update(admin_reviewed_by=None, admin_reviewed_at=None)
    db.update_visit(visit["id"], payload)
    return {"ok": True}
