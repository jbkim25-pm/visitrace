"""구글 인증(메일 발송, 블랙박스 저장). 토큰은 서버 환경변수(*_JSON) 또는 PC의 파일에서 읽고,
갱신한 토큰은 메모리에만 둔다(서버 디스크에 열쇠를 새로 쓰지 않는다)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

_lock = threading.Lock()
_cache: dict[str, Credentials] = {}


class GoogleNotConnected(RuntimeError):
    """구글 계정이 연결되지 않았거나 인증이 만료된 상태."""


def credentials(label: str, token_json: str, token_path: Path) -> Credentials:
    with _lock:
        creds = _cache.get(label)
        if creds is None:
            if not token_json and not token_path.exists():
                raise GoogleNotConnected(f"{label}이(가) 아직 연결되지 않았습니다.")
            info = json.loads(token_json or token_path.read_text(encoding="utf-8"))
            creds = _cache[label] = Credentials.from_authorized_user_info(info)
        if not creds.valid:
            if not creds.refresh_token:
                raise GoogleNotConnected(f"{label} 인증을 갱신할 수 없습니다.")
            try:
                creds.refresh(Request())
            except RefreshError as e:
                _cache.pop(label, None)
                raise GoogleNotConnected(f"{label} 인증이 만료되었습니다.") from e
        return creds
