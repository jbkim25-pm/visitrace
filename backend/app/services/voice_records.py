"""
음성기록(블랙박스) 서비스 — 파일명, 조회 범위(권한), 집계, 다운로드 신청.

[조회 범위]  방문간호사: 내 녹음만 / 센터장: 우리 센터 전체 / 시스템관리자: 전체 센터
[듣기]      조회 범위 안의 녹음은 모두 들을 수 있다.
[다운로드]  시스템관리자만 가능하다. 센터장은 신청만 하고, 시스템관리자가 내려받아 전달한 뒤 처리 완료로 바꾼다.
[텍스트 변환] 시스템관리자만 한다(개인정보 *** 가림). 간호사(내 녹음)·센터장(센터 녹음)은 신청만 하고,
           시스템관리자가 녹취록 파일을 전달한 뒤 처리 완료로 바꾼다.
녹음 파일과 그 정보는 구글 드라이브가 원본이고(drive_service), DB에는 다운로드 신청만 저장한다.
[암호화]   파일 내용은 올리기 전에 AES-256-GCM으로 암호화하고(voice_crypto), 들을 때 앱 안에서만 푼다.
[개인정보] 드라이브의 파일명과 꼬리표에는 환자 이름을 넣지 않는다(환자 id만). 화면의 환자 이름과 파일명은 DB에서 채운다.
[보관]     올린 지 30일(config.VOICE_RETENTION_DAYS)이 지난 녹음은 영구 삭제한다(purge_expired).
           서버에 예약 실행이 없으므로 음성기록 화면을 쓸 때 최대 6시간에 한 번 뒤에서 정리한다.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time

from googleapiclient.errors import HttpError

from app import accounts, config, db
from app.services import drive_service, voice_crypto
from app.services.filename_utils import sanitize_filename_part
from app.services.schedules import KST, day_start

REQUEST_LABELS = {"pending": "신청 중", "approved": "처리 완료", "rejected": "반려"}
KIND_DOWNLOAD, KIND_TRANSCRIPT = "download", "transcript"
KIND_LABELS = {KIND_DOWNLOAD: "다운로드", KIND_TRANSCRIPT: "텍스트 변환"}
ENC_SUFFIX = ".enc"
NOTICE = f"음성 파일은 암호화되어 저장되고 {config.VOICE_RETENTION_DAYS}일 이후 삭제됩니다."
_PURGE_EVERY = 6 * 3600
_purge_lock = threading.Lock()
_last_purge = 0.0
log = logging.getLogger(__name__)


def extension_for(mime: str) -> str:
    base = (mime or "").split(";")[0].strip().lower()
    return {"audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg", "audio/wav": "wav"}.get(base, "webm")


def build_file_name(recorded_at: datetime.datetime, recipient_name: str, mime: str) -> str:
    """날짜_시간_환자명 (예: 20261221_143005_홍길동.webm)"""
    return f"{recorded_at:%Y%m%d_%H%M%S}_{sanitize_filename_part(recipient_name)}.{extension_for(mime)}"


def drive_file_name(recorded_at: datetime.datetime, mime: str) -> str:
    """드라이브에 저장하는 이름: 날짜_시간_무작위값 (환자 이름 없음, 예: 20261221_143005_a1b2c3d4.webm.enc)"""
    return f"{recorded_at:%Y%m%d_%H%M%S}_{secrets.token_hex(4)}.{extension_for(mime)}{ENC_SUFFIX}"


def _prop(key: str, value: str) -> str:
    """드라이브 꼬리표는 키+값이 UTF-8 124바이트를 넘을 수 없다."""
    return str(value).encode("utf-8")[: 124 - len(key)].decode("utf-8", "ignore")


def upload_recording(pending: dict, nurse: dict, institution: dict) -> dict:
    """pending: {bytes, mime, recorded_at(KST), duration, recipient_id, recipient_name, file_name}"""
    recorded_at: datetime.datetime = pending["recorded_at"]
    props = {
        "vt_type": "voice",
        "vt_institution_id": institution["id"],
        "vt_nurse_id": nurse["id"],
        "vt_nurse_name": nurse["name"],
        "vt_recipient_id": pending["recipient_id"],
        "vt_recorded_at": recorded_at.isoformat(timespec="seconds"),
        "vt_duration": str(int(pending["duration"])),
        "vt_mime": pending["mime"].split(";")[0],
        "vt_enc": voice_crypto.ALGORITHM,
    }
    encrypted = voice_crypto.encrypt(pending["bytes"])   # 키가 없으면 여기서 멈추고 아무것도 올리지 않는다
    result = drive_service.upload(
        encrypted, drive_file_name(recorded_at, pending["mime"]), "application/octet-stream",
        institution["id"], sanitize_filename_part(institution["name"]),
        {k: _prop(k, v) for k, v in props.items()},
    )
    maybe_purge()
    return result


def device_key(user: dict) -> str:
    """휴대폰·PC에 임시 보관하는 녹음의 암호화 키. 로그인한 본인에게만 주고 기기에는 저장하지 않으므로
    기기를 잃어버려도 로그인하지 않으면 녹음을 풀 수 없다."""
    return hmac.new(voice_crypto._key(), f"device-recording:{user['id']}".encode(), hashlib.sha256).hexdigest()


def _cutoff() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=config.VOICE_RETENTION_DAYS)


def _rfc3339(t: datetime.datetime) -> str:
    return t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def purge_expired() -> int:
    """보관 기간이 지난 녹음을 드라이브에서 영구 삭제하고 지운 건수를 돌려준다."""
    deleted = 0
    for f in drive_service.list_files({"vt_type": "voice"}, created_before=_rfc3339(_cutoff())):
        try:
            drive_service.delete(f["id"])
            deleted += 1
        except HttpError as e:
            if e.resp.status != 404:   # 이미 지워진 파일은 넘어간다
                log.warning("음성기록 삭제 실패 %s: %s", f["id"], e)
    return deleted


def maybe_purge() -> None:
    """마지막 정리 후 6시간이 지났으면 뒤에서 정리한다. 화면은 기다리지 않는다."""
    global _last_purge
    with _purge_lock:
        if time.time() - _last_purge < _PURGE_EVERY:
            return
        _last_purge = time.time()

    def run():
        try:
            n = purge_expired()
            if n:
                log.info("보관 기간이 지난 음성기록 %d건 삭제", n)
        except Exception as e:   # 다음 주기에 다시 시도한다
            log.warning("음성기록 정리 실패: %s", e)
    threading.Thread(target=run, daemon=True, name="voice-purge").start()


def search(user: dict, institution_id: str | None, date_from: datetime.date, date_to: datetime.date) -> list[dict]:
    """기간 내 녹음 목록(최신순). 요청한 센터와 관계없이 로그인한 사용자의 범위로 제한한다."""
    role = user.get("role")
    props = {"vt_type": "voice"}
    if role != accounts.SYSADMIN:
        institution_id = user.get("institution_id")
        if not institution_id:
            return []
    if role == accounts.NURSE:
        props["vt_nurse_id"] = user["id"]
    if institution_id:
        props["vt_institution_id"] = institution_id

    # 업로드는 항상 녹음 뒤에 일어나므로 시작일 이전에 올라온 파일은 볼 필요가 없다.
    maybe_purge()
    created_from = max(day_start(date_from), _cutoff())   # 보관 기간이 지난 녹음은 지워지기 전이라도 보이지 않는다
    names = {r["id"]: r["name"] for r in db.list_recipients(institution_id)}
    rows = []
    for f in drive_service.list_files(props, created_from=_rfc3339(created_from)):
        p = f.get("appProperties") or {}
        try:
            recorded_at = datetime.datetime.fromisoformat(p["vt_recorded_at"]).astimezone(KST)
        except (KeyError, ValueError):
            continue
        if not date_from <= recorded_at.date() <= date_to:
            continue
        rows.append(_to_row(f, recorded_at, names))
    return sorted(rows, key=lambda r: r["recorded_at"], reverse=True)


def _to_row(f: dict, recorded_at: datetime.datetime, names: dict) -> dict:
    p = f.get("appProperties") or {}
    mime = p.get("vt_mime") or f.get("mimeType")
    # 예전 파일은 꼬리표에 이름이 있었다. 지금은 DB의 이름을 쓴다.
    recipient = names.get(p.get("vt_recipient_id")) or p.get("vt_recipient_name") or "-"
    return {
        "id": f["id"], "name": build_file_name(recorded_at, recipient, mime), "drive_name": f["name"], "mime": mime,
        "size": int(f.get("size") or 0), "encrypted": bool(p.get("vt_enc")),
        "recorded_at": recorded_at, "date": recorded_at.date(), "duration": int(p.get("vt_duration") or 0),
        "institution_id": p.get("vt_institution_id"), "nurse_id": p.get("vt_nurse_id"),
        "nurse_name": p.get("vt_nurse_name") or "-", "recipient_name": recipient,
    }


def row_for_file(file_id: str) -> dict:
    """신청 처리 화면에서 쓰는 녹음 한 건의 정보 (드라이브 꼬리표 기준)."""
    try:
        f = drive_service.get_file(file_id)
    except HttpError as e:
        if e.resp.status == 404:
            raise FileNotFoundError(f"보관 기간({config.VOICE_RETENTION_DAYS}일)이 지나 삭제된 녹음입니다.") from e
        raise
    p = f.get("appProperties") or {}
    recorded_at = datetime.datetime.fromisoformat(p["vt_recorded_at"]).astimezone(KST)
    names = {r["id"]: r["name"] for r in db.list_recipients(p.get("vt_institution_id"))}
    return _to_row(f, recorded_at, names)


def count_by(rows: list[dict], *keys: str) -> list[tuple[tuple, int]]:
    """keys 값의 조합별 녹음 수 (예: count_by(rows, 'institution_id', 'nurse_id', 'date'))."""
    counts: dict[tuple, int] = {}
    for r in rows:
        k = tuple(r[key] for key in keys)
        counts[k] = counts.get(k, 0) + 1
    return list(counts.items())


def format_duration(seconds: int) -> str:
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def format_size(size: int) -> str:
    return f"{size / 1024 / 1024:.1f}MB" if size >= 1024 * 1024 else f"{max(1, size // 1024)}KB"


# ----------------------------------------------------------------------
# 다운로드 신청
# ----------------------------------------------------------------------
def latest_requests(user: dict) -> dict[tuple[str, str], dict]:
    """내가 신청한 것 중 (파일 id, 종류)별 가장 최근 신청"""
    latest: dict[tuple[str, str], dict] = {}
    for r in db.list_voice_requests(requested_by=user["id"]):   # 최신순
        latest.setdefault((r["drive_file_id"], r.get("kind") or KIND_DOWNLOAD), r)
    return latest


def _create_requests(user: dict, rows: list[dict], kind: str) -> int:
    mine = latest_requests(user)
    payload = [{
        "drive_file_id": r["id"], "file_name": r["name"], "institution_id": r["institution_id"],
        "requested_by": user["id"], "kind": kind,
    } for r in rows if (mine.get((r["id"], kind)) or {}).get("status") != "pending"]
    if payload:
        db.create_voice_requests(payload)
    return len(payload)


def request_downloads(user: dict, rows: list[dict]) -> int:
    """센터장의 다운로드 신청. 이미 신청 중인 파일은 건너뛰고 새로 신청한 건수를 돌려준다."""
    if user.get("role") != accounts.CENTER_HEAD:
        raise PermissionError("센터장만 다운로드를 신청할 수 있습니다.")
    return _create_requests(user, rows, KIND_DOWNLOAD)


def request_transcripts(user: dict, rows: list[dict]) -> int:
    """간호사(내 녹음)·센터장(우리 센터 녹음)의 텍스트 변환 신청. 새로 신청한 건수를 돌려준다."""
    role = user.get("role")
    if role == accounts.NURSE:
        allowed = all(r.get("nurse_id") == user["id"] for r in rows)
    elif role == accounts.CENTER_HEAD:
        allowed = bool(user.get("institution_id")) and all(r.get("institution_id") == user["institution_id"] for r in rows)
    else:
        allowed = False
    if not allowed:
        raise PermissionError("간호사는 본인 녹음, 센터장은 센터 녹음만 텍스트 변환을 신청할 수 있습니다.")
    return _create_requests(user, rows, KIND_TRANSCRIPT)


def decide_request(user: dict, request_id: str, approve: bool) -> None:
    if user.get("role") != accounts.SYSADMIN:
        raise PermissionError("시스템관리자만 처리할 수 있습니다.")
    db.update_voice_request(request_id, {
        "status": "approved" if approve else "rejected",
        "decided_by": user["id"],
        "decided_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })


def fetch_audio(user: dict, file_id: str) -> bytes:
    """파일 내용을 꺼내는 유일한 통로. 화면이 넘긴 값이 아니라 드라이브의 꼬리표로 권한을 확인한다.
    돌려주는 값은 복호화한 음성이다."""
    try:
        props = drive_service.get_file(file_id).get("appProperties") or {}
    except HttpError as e:
        if e.resp.status == 404:
            raise FileNotFoundError(f"보관 기간({config.VOICE_RETENTION_DAYS}일)이 지나 삭제된 녹음입니다.") from e
        raise
    role = user.get("role")
    allowed = props.get("vt_type") == "voice" and (
        role == accounts.SYSADMIN
        or (role == accounts.CENTER_HEAD and bool(user.get("institution_id"))
            and props.get("vt_institution_id") == user["institution_id"])
        or (role == accounts.NURSE and props.get("vt_nurse_id") == user["id"])
    )
    if not allowed:
        raise PermissionError("이 녹음을 들을 권한이 없습니다.")
    return voice_crypto.decrypt(drive_service.download(file_id))


# ----------------------------------------------------------------------
# 녹취록 (개인정보 가림)
# ----------------------------------------------------------------------
def masked_transcript(user: dict, row: dict) -> tuple[str, int]:
    """녹음을 텍스트로 바꾸고 개인정보를 *** 로 가린 결과 (가린 글, 가린 곳 수).
    시스템관리자만 할 수 있다. 복호화는 fetch_audio 가 한다. 가리기 전 원문은 저장하지 않는다."""
    from app.services import pii_masking, stt_service

    if user.get("role") != accounts.SYSADMIN:
        raise PermissionError("텍스트 변환은 시스템관리자만 할 수 있습니다. 변환 신청을 이용해주세요.")

    audio = fetch_audio(user, row["id"])
    ext = {"audio/mp4": "m4a", "audio/ogg": "ogg", "audio/wav": "wav"}.get((row.get("mime") or "").split(";")[0], "webm")
    # 화자 구분 전용 모델(gpt-4o-transcribe-diarize)은 7분 녹음에 2분 30초가 걸려 쓰지 않는다.
    # 빠른 변환(gpt-transcribe, 7분 녹음에 약 10초) 뒤, 문장마다 말한 사람을 AI로 정한다. 문장은 고치지 않는다.
    text = stt_service.transcribe_audio(audio, filename=f"recording.{ext}")
    if not text:
        return "", 0
    turns = _speaker_turns(text, row)
    # 줄 앞에 표시용 기호(⟦1⟧)를 두고 말한 내용만 가린 뒤, 기호를 화자 표시로 바꾼다.
    body = "\n".join(f"⟦{i}⟧ {t['text']}" for i, t in enumerate(turns))
    names = [r["name"] for r in db.list_recipients(row.get("institution_id"))]
    names += [a["name"] for a in db.list_accounts() if a.get("name")]
    names += [row.get("recipient_name") or "", row.get("nurse_name") or ""]
    masked, count = pii_masking.mask(body, [n for n in names if n and n != "-"])
    for i, t in enumerate(turns):
        masked = masked.replace(f"⟦{i}⟧", f"{t['label']}:", 1)
    return masked, count


# 화자 표시에 간호사·환자 이름을 넣는다. False 로 바꾸면 "간호사:", "환자:" 처럼 역할만 적는다.
SPEAKER_LABEL_NAMES = True
_ROLES = ("nurse", "patient", "guardian1", "guardian2", "guardian3", "other", "unknown")


def _speaker_turns(text: str, row: dict) -> list[dict]:
    """받아 적은 글을 문장으로 나누고, 문장마다 말한 사람을 정해 같은 사람의 문장을 이어 붙인다.
    [{"label": "간호사 이간호", "text": "..."}]. 문장은 원문 그대로 쓰고 AI는 역할만 고른다.
    누가 말했는지 확실하지 않은 문장은 '화자 확인 필요' 로 둔다(말한 사람이 뒤바뀌지 않게)."""
    from app.services import gpt_mapping_service

    sentences = [x.strip() for x in re.split(r"(?<=[.?!。])\s+|\n+", text) if x.strip()]
    roles: list = []
    try:
        res = gpt_mapping_service._get_client().chat.completions.create(
            model=config.OPENAI_MAPPING_MODEL,
            extra_body={"reasoning_effort": "medium"},
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": (
                "방문간호 현장 녹음을 받아 적은 문장들이다. 대화의 흐름을 보고 번호마다 말한 사람의 역할을 골라 "
                '{"0": "nurse", "1": "patient", ...} 처럼 모든 번호를 빠짐없이 JSON으로만 답한다. '
                "역할: nurse(방문간호사), patient(환자·수급자 본인), guardian1·guardian2·guardian3(보호자·가족, 사람마다 번호를 달리), "
                "other(그 밖의 사람이나 방송·영상 소리), unknown(문맥만으로 확실하지 않음). "
                "간호사는 측정값·처치를 알려주고 '~해드릴게요', '~재볼게요'처럼 해 줄 일을 말하며 어르신께 묻는다. "
                "환자는 증상을 말하고 대답하며 고마움을 표한다. "
                "확실하지 않으면 unknown 으로 둔다.")},
                {"role": "user", "content": "\n".join(f"{i}. {x}" for i, x in enumerate(sentences))}],
        )
        found = json.loads(res.choices[0].message.content or "{}")
        roles = [found.get(str(i), "unknown") for i in range(len(sentences))]
    except Exception:
        roles = []
    if len(roles) != len(sentences):   # 역할을 못 정하면 나누지 않고 그대로 보여준다
        roles = ["unknown"] * len(sentences)

    nurse = (row.get("nurse_name") or "").strip(" -") if SPEAKER_LABEL_NAMES else ""
    patient = (row.get("recipient_name") or "").strip(" -") if SPEAKER_LABEL_NAMES else ""
    used = [str(r).lower() for r in roles]
    many_guardians = len({r for r in used if r.startswith("guardian")}) > 1
    def label(role: str) -> str:
        if role == "nurse":
            return f"간호사 {nurse}".strip()
        if role == "patient":
            return f"환자 {patient}".strip()
        if role.startswith("guardian"):
            return f"보호자 {role[-1]}" if many_guardians else "보호자"
        if role == "other":
            return "기타"
        return "화자 확인 필요"

    turns: list[dict] = []
    for sentence, role in zip(sentences, used):
        name = label(role if role in _ROLES else "unknown")
        if turns and turns[-1]["label"] == name:
            turns[-1]["text"] += " " + sentence
        else:
            turns.append({"label": name, "text": sentence})
    return turns


def transcript_eta(seconds: int) -> str:
    """텍스트 변환 예상 시간. 실측: 30초 녹음 약 5초, 6분 55초 녹음 약 17초(받기·변환·화자 정하기·가림 포함).
    여유를 두어 10초 + 녹음 1분당 3초로 잡는다(1시간 녹음은 약 3분)."""
    est = 10 + int(seconds) * 3 // 60
    if est < 60:
        return f"약 {max(10, (est + 9) // 10 * 10)}초"
    return f"약 {(est + 59) // 60}분"


def transcript_file_name(row: dict) -> str:
    """녹취록 파일명에는 환자 이름을 넣지 않는다 (예: 20261224_161312_녹취록.txt)."""
    return f"{row['recorded_at']:%Y%m%d_%H%M%S}_녹취록.txt"
