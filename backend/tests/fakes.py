"""시험용 대역 — OpenAI, Gmail, 구글 드라이브를 부르지 않고 메모리 안에서 흉내 낸다. 운영 코드에는 들어가지 않는다."""
from __future__ import annotations

import datetime
import itertools
from types import SimpleNamespace

from googleapiclient.errors import HttpError

from app import accounts, db
from app.schemas import CareItem, VisitFormData
from app.services import drive_service, email_service, gpt_mapping_service, pii_masking, stt_service, voice_records

PASSWORD = "Test1234pw"
sent_mail: list[dict] = []
drive: dict[str, dict] = {}
_no = itertools.count(1)


def _upload(data, name, mime, institution_id, institution_name, props):
    fid = f"file{next(_no)}"
    drive[fid] = {"meta": {"id": fid, "name": name, "size": str(len(data)), "mimeType": mime, "appProperties": props,
                           "createdTime": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}, "data": data}
    return drive[fid]["meta"]


def _get(fid):
    if fid not in drive:
        raise HttpError(SimpleNamespace(status=404, reason="notFound"), b"{}")
    return drive[fid]["meta"]


def _list(props, created_from=None, created_before=None):
    return [f["meta"] for f in list(drive.values())
            if all(f["meta"]["appProperties"].get(k) == v for k, v in props.items())
            and (not created_from or f["meta"]["createdTime"] >= created_from)
            and (not created_before or f["meta"]["createdTime"] < created_before)]


def _form(transcript):
    return VisitFormData(
        bp_systolic=130, bp_diastolic=80, pulse=72, temperature=36.5,
        health_management=[CareItem(item="투약관리", checked=True, minutes=10, detail="혈압약 복용 확인")],
        nursing_management=[CareItem(item="욕창관리", checked=True, minutes=20, detail="꼬리뼈 부위 소독 드레싱"),
                            CareItem(item="처음보는항목", checked=True, minutes=5)],
        special_notes="보호자에게 엘튜브 관리 교육함", overall_confidence=92, low_confidence_terms=["엘튜브"])


def install() -> None:
    drive_service.upload, drive_service.get_file, drive_service.list_files = _upload, _get, _list
    drive_service.download = lambda fid: (_get(fid), drive[fid]["data"])[1]
    drive_service.delete = lambda fid: drive.pop(fid, None)
    stt_service.transcribe_audio = lambda audio, filename="": "오늘 혈압 130에 80, 체온 36.5도입니다."
    gpt_mapping_service.map_transcript_to_form = _form
    pii_masking._ai_spans = lambda text: []
    voice_records._speaker_turns = lambda text, row: [{"label": "간호사", "text": text + " 홍길동 010-1234-5678"}]
    email_service.send_pdf = lambda to, subject, body, filename, pdf: sent_mail.append(
        {"to": to, "subject": subject, "filename": filename, "pdf": pdf})


def seed() -> dict:
    """센터 두 곳과 역할별 계정, 대상자. 모두 가짜 정보다."""
    out: dict = {}
    for key, name in (("a", "행복방문간호센터"), ("b", "다른센터")):
        c = out[f"center_{key}"] = db.create_institution({"name": name, "manager_email": f"manager-{key}@example.com"})
        for role, label in (("nurse", "이간호"), ("center_head", "김센터")):
            out[f"{role}_{key}"] = db.create_account({
                "name": f"{label}{key.upper()}", "role": role, "institution_id": c["id"], "login_id": f"{role}.{key}",
                "password_hash": accounts.hash_password(PASSWORD)})
        out[f"recipient_{key}"] = db.create_recipient({"institution_id": c["id"], "name": "홍길동" if key == "a" else "박다른",
                                                       "birth_date": "1945-03-02", "ltci_grade": "3등급"})
    out["sysadmin"] = db.create_account({"name": "시스템관리자", "role": "sysadmin", "login_id": "admin",
                                         "password_hash": accounts.hash_password(PASSWORD)})
    out["new_nurse"] = db.create_account({"name": "새간호", "role": "nurse", "institution_id": out["center_a"]["id"], "login_id": "new.nurse",
                                          "password_hash": accounts.hash_password(PASSWORD), "must_change_password": True})
    return out
