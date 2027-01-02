"""Gmail API 로 센터 관리자에게 기록지 도착을 알린다.

메일은 외부(구글, 받는 사람의 메일함)에 남으므로 환자 정보와 기록지 PDF를 넣지 않는다. 내용은 로그인해서 확인한다.
"""
from __future__ import annotations

import base64
from email.message import EmailMessage

from googleapiclient.discovery import build

from app import config
from app.services import google_auth

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]


def send_notice(to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["To"], message["Subject"] = to, subject
    message.set_content(body)
    creds = google_auth.credentials("메일 발송 계정", config.GMAIL_TOKEN_JSON, config.GMAIL_TOKEN_PATH)
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    service.users().messages().send(
        userId="me", body={"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}).execute()


def mask_email(email: str | None) -> str:
    """kimjb25@daum.net -> k******@daum.net"""
    if not email or "@" not in email:
        return ""
    local, domain = email.rsplit("@", 1)
    return f"{local[0] + '*' * (len(local) - 1) if len(local) > 1 else '*'}@{domain}"


NOTICE_SUBJECT = "[VisiTrace] 새 방문간호 기록지가 도착했습니다"


def notice_body() -> str:
    """받는 사람을 포함해 누구의 기록인지 알 수 있는 내용은 넣지 않는다."""
    where = f"아래 주소로 로그인한 뒤 확인해주세요.\n{config.SITE_URL}/records\n\n" if config.SITE_URL else "VisiTrace에 로그인한 뒤 확인해주세요.\n\n"
    return (
        "새 방문간호 기록지가 도착했습니다.\n"
        f"{where}"
        "※ 개인정보 보호를 위해 메일에는 기록 내용을 담지 않습니다.\n"
        "※ 본 알림은 국민건강보험공단 제출 절차를 대체하지 않습니다.\n\n"
        "본 메일은 VisiTrace에서 자동 발송되었습니다."
    )
