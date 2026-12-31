"""Gmail API 로 기록지 PDF를 센터 관리자에게 보낸다. PDF는 메모리에서 바로 첨부하고 파일로 남기지 않는다."""
from __future__ import annotations

import base64
from email.message import EmailMessage

from googleapiclient.discovery import build

from app import config
from app.services import google_auth

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]


def send_pdf(to: str, subject: str, body: str, filename: str, pdf: bytes) -> None:
    message = EmailMessage()
    message["To"], message["Subject"] = to, subject
    message.set_content(body)
    message.add_attachment(pdf, maintype="application", subtype="pdf", filename=filename)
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


def default_subject(recipient_name: str, visit_date: str) -> str:
    return f"[VisiTrace] {recipient_name} 어르신 방문기록 - {visit_date}"


def default_body(nurse_name: str, recipient_name: str, visit_date: str) -> str:
    return (
        f"{recipient_name} 어르신의 {visit_date}자 방문간호 기록(별지 제14호서식)을 첨부합니다.\n\n"
        f"담당 간호사: {nurse_name}\n\n"
        "※ 본 파일은 AI가 작성한 초안을 담당 간호사가 직접 확인·수정한 기록입니다.\n"
        "※ 본 이메일 발송은 국민건강보험공단 제출 절차를 대체하지 않습니다.\n\n"
        "본 메일은 VisiTrace에서 자동 발송되었습니다."
    )
