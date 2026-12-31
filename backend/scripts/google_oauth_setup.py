"""
앱이 쓸 구글 계정 연결 — 메일 발송(Gmail)과 음성기록 저장(Drive)을 한 번의 로그인으로 연결한다.
계정을 바꿀 때도 이 스크립트를 다시 실행하고 앱을 재시작하면 된다. (브라우저가 있는 PC에서 실행)

준비 (Google Cloud Console, credentials.json 을 만든 프로젝트)
    - 'Gmail API' 와 'Google Drive API' 사용 설정
    - OAuth 동의 화면이 '테스트' 상태면 테스트 사용자에 연결할 계정 추가

사용법:
    python backend/scripts/google_oauth_setup.py          # 로그인해서 연결
    python backend/scripts/google_oauth_setup.py --test   # 연결 후 1초짜리 테스트 음성을 올리고 다시 조회

GOOGLE_ACCOUNT_EMAIL(기본값은 backend/app/config.py) 계정으로 로그인했을 때만 token.json 과 drive_token.json 을 저장한다.
"""
import argparse
import datetime
import io
import json
import math
import struct
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google_auth_oauthlib.flow import InstalledAppFlow  # noqa: E402

from app import config  # noqa: E402
from app.services import drive_service, email_service, voice_records  # noqa: E402
from app.services.schedules import now_kst  # noqa: E402


def connect() -> None:
    print(f"브라우저 창에서 {config.GOOGLE_ACCOUNT_EMAIL} 계정으로 로그인하고, 요청하는 권한을 모두 허용해주세요...")
    scopes = {config.GMAIL_TOKEN_PATH: email_service.SCOPES, config.DRIVE_TOKEN_PATH: drive_service.SCOPES}
    flow = InstalledAppFlow.from_client_secrets_file(
        str(config.GMAIL_CREDENTIALS_PATH), [s for group in scopes.values() for s in group],
    )
    creds = flow.run_local_server(
        port=0, access_type="offline", prompt="consent", login_hint=config.GOOGLE_ACCOUNT_EMAIL,
    )
    account = drive_service.account_email(creds)
    if account.lower() != config.GOOGLE_ACCOUNT_EMAIL.lower():
        sys.exit(f"{account} 계정으로 로그인되어 저장하지 않았습니다. {config.GOOGLE_ACCOUNT_EMAIL} 로 다시 로그인해주세요.")
    # 기능별 토큰 파일에는 그 기능에 필요한 권한만 적는다.
    for path, group in scopes.items():
        Path(path).write_text(json.dumps({**json.loads(creds.to_json()), "scopes": group}), encoding="utf-8")
    print(f"연결했습니다: {account} (메일 발송, 음성기록 저장). 실행 중인 앱은 재시작해주세요.")


def test_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000))) for i in range(16000)
        ))
    return buf.getvalue()


def run_test() -> None:
    from app import db

    center = db.list_institutions()[0]
    now = now_kst()
    data = test_wav()
    name = voice_records.build_file_name(now, "테스트환자", "audio/wav")
    created = voice_records.upload_recording({
        "bytes": data, "mime": "audio/wav", "recorded_at": now, "duration": 1,
        "recipient_id": "test", "recipient_name": "테스트환자", "file_name": name,
    }, {"id": "test", "name": "테스트간호사"}, center)
    print(f"업로드 완료: {drive_service.ROOT_FOLDER}/{drive_service.SERVICE_FOLDER}/{center['name']}/{name}")
    assert drive_service.download(created["id"]) == data, "내려받은 내용이 원본과 다릅니다."
    print("내려받기 확인: 원본과 같습니다.")
    found = voice_records.search({"role": "sysadmin"}, center["id"], now.date() - datetime.timedelta(days=1), now.date())
    print("앱 조회 확인:", "목록에 보입니다." if any(r["id"] == created["id"] for r in found)
          else "아직 목록에 없습니다(드라이브 색인 지연일 수 있으니 잠시 뒤 앱에서 확인하세요).")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--test", action="store_true", help="연결 후 테스트 음성파일을 올려 확인")
    args = p.parse_args()
    connect()
    if args.test:
        run_test()


if __name__ == "__main__":
    main()
