"""
파일명 생성 유틸.
요청사항: "날짜 + 환자 이름"으로 파일명을 생성하고, 이후 저장 시 수정 가능해야 함.
"""
import re
import datetime


def sanitize_filename_part(text: str) -> str:
    """파일명에 쓸 수 없는 문자를 제거/치환한다."""
    text = text.strip()
    text = re.sub(r"[\\/:*?\"<>|]+", "", text)
    text = re.sub(r"\s+", "_", text)
    return text or "무제"


def build_default_filename(visit_date: datetime.date | str, recipient_name: str, ext: str = "pdf") -> str:
    """
    기본 파일명 = YYYYMMDD_수급자명_별지14호.pdf
    간호사가 화면에서 직접 수정할 수 있도록, 이 값은 '기본값 제안'으로만 사용한다.
    """
    if isinstance(visit_date, str):
        date_str = visit_date.replace("-", "")
    else:
        date_str = visit_date.strftime("%Y%m%d")
    name = sanitize_filename_part(recipient_name)
    return f"{date_str}_{name}_별지14호.{ext}"


def ensure_extension(filename: str, ext: str = "pdf") -> str:
    """사용자가 파일명을 수정하면서 확장자를 지웠을 경우 다시 붙여준다."""
    filename = filename.strip()
    if not filename.lower().endswith(f".{ext}"):
        filename = f"{filename}.{ext}"
    return filename
