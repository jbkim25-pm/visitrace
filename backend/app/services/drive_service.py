"""
구글 드라이브 연동 — 음성기록(블랙박스) 파일 저장/조회.

폴더 구조:  내 드라이브 / VisiTrace음성기록 / 방문간호 / <센터명> / YYYYMMDD_HHMMSS_무작위값.webm.enc
(파일 내용은 voice_crypto 로 암호화한 것이다.)

- 폴더는 첫 업로드 때 앱이 만들고, 다음부터는 그 폴더를 쓴다.
- 센터 폴더와 음성 파일에는 appProperties(이 앱만 읽을 수 있는 꼬리표)로 센터/간호사/날짜를 붙인다.
  조회와 집계는 이 꼬리표로 하므로 드라이브에서 파일 이름을 바꾸거나 옮겨도 앱에서 계속 보인다.
- 인증은 메일 발송(token.json)과 분리된 DRIVE_TOKEN_PATH(drive_token.json)를 쓴다.
  최초 1회 `python backend/scripts/google_oauth_setup.py` 를 실행해 만든다. 앱 화면에서는 브라우저 인증을 시작하지 않는다.
"""
from __future__ import annotations

import io
import threading

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app import config
from app.services import google_auth

# 이 앱이 만든 폴더/파일만 접근하는 권한. 사람이 드라이브에서 직접 만든 폴더는 앱에 보이지 않는다.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

ROOT_FOLDER = "VisiTrace음성기록"
SERVICE_FOLDER = "방문간호"
FOLDER_MIME = "application/vnd.google-apps.folder"
FILE_FIELDS = "id,name,size,mimeType,createdTime,appProperties"

_folder_lock = threading.Lock()   # 동시에 업로드해도 같은 센터 폴더가 두 개 생기지 않게 한다


def get_credentials() -> Credentials:
    return google_auth.credentials("음성기록서버", config.DRIVE_TOKEN_JSON, config.DRIVE_TOKEN_PATH)


def _service():
    # googleapiclient 연결은 스레드 간 공유가 안전하지 않으므로 호출할 때마다 새로 만든다.
    return build("drive", "v3", credentials=get_credentials(), cache_discovery=False)


def _q(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def account_email(creds: Credentials) -> str:
    svc = build("drive", "v3", credentials=creds, cache_discovery=False)
    about = svc.about().get(fields="user(emailAddress)").execute(num_retries=3)
    return about["user"]["emailAddress"]


# ----------------------------------------------------------------------
# 폴더
# ----------------------------------------------------------------------
def _first_folder(svc, query: str) -> str | None:
    res = svc.files().list(
        q=f"mimeType = '{FOLDER_MIME}' and trashed = false and 'me' in owners and {query}",
        orderBy="createdTime", pageSize=1, fields="files(id)",
    ).execute(num_retries=3)
    return res["files"][0]["id"] if res.get("files") else None


def _create_folder(svc, name: str, parent_id: str | None, props: dict | None = None) -> str:
    body: dict = {"name": name, "mimeType": FOLDER_MIME}
    if parent_id:
        body["parents"] = [parent_id]
    if props:
        body["appProperties"] = props
    return svc.files().create(body=body, fields="id").execute(num_retries=3)["id"]


def _center_folder(svc, institution_id: str, institution_name: str) -> str:
    """루트/방문간호/<센터명> 폴더 id. 없는 단계는 만든다."""
    with _folder_lock:
        root = _first_folder(svc, f"name = '{_q(ROOT_FOLDER)}'") or _create_folder(svc, ROOT_FOLDER, None)
        service = (
            _first_folder(svc, f"name = '{_q(SERVICE_FOLDER)}' and '{root}' in parents")
            or _create_folder(svc, SERVICE_FOLDER, root)
        )
        # 센터는 이름이 바뀌거나 겹칠 수 있으므로 이름이 아니라 센터 id 꼬리표로 찾는다.
        return _first_folder(
            svc,
            f"'{service}' in parents and "
            f"appProperties has {{ key='vt_institution_id' and value='{_q(institution_id)}' }}",
        ) or _create_folder(svc, institution_name, service, {"vt_institution_id": institution_id})


# ----------------------------------------------------------------------
# 파일
# ----------------------------------------------------------------------
def upload(data: bytes, name: str, mime: str, institution_id: str, institution_name: str, props: dict) -> dict:
    svc = _service()
    folder = _center_folder(svc, institution_id, institution_name)
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime, chunksize=4 * 1024 * 1024, resumable=True)
    request = svc.files().create(
        body={"name": name, "parents": [folder], "appProperties": props}, media_body=media, fields=FILE_FIELDS,
    )
    response = None
    while response is None:
        _, response = request.next_chunk(num_retries=5)
    if int(response.get("size") or 0) != len(data):
        raise RuntimeError("업로드된 파일 크기가 원본과 다릅니다. 다시 시도해주세요.")
    return response


def list_files(props: dict, created_from: str | None = None, created_before: str | None = None) -> list[dict]:
    """꼬리표가 모두 일치하는 파일 전체. created_from / created_before 는 RFC3339 시각."""
    clauses = ["trashed = false", f"mimeType != '{FOLDER_MIME}'"]
    clauses += [f"appProperties has {{ key='{k}' and value='{_q(v)}' }}" for k, v in props.items()]
    if created_from:
        clauses.append(f"createdTime >= '{created_from}'")
    if created_before:
        clauses.append(f"createdTime < '{created_before}'")
    svc, files, token = _service(), [], None
    while True:
        res = svc.files().list(
            q=" and ".join(clauses), pageSize=1000, pageToken=token,
            fields=f"nextPageToken,files({FILE_FIELDS})",
        ).execute(num_retries=3)
        files += res.get("files", [])
        token = res.get("nextPageToken")
        if not token:
            return files


def get_file(file_id: str) -> dict:
    return _service().files().get(fileId=file_id, fields=FILE_FIELDS).execute(num_retries=3)


def delete(file_id: str) -> None:
    """휴지통을 거치지 않고 영구 삭제한다."""
    _service().files().delete(fileId=file_id).execute(num_retries=3)


def download(file_id: str) -> bytes:
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, _service().files().get_media(fileId=file_id))
    done = False
    while not done:
        _, done = downloader.next_chunk(num_retries=3)
    return buf.getvalue()
