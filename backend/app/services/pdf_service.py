"""
별지 제14호서식(장기요양급여 제공기록지-방문간호) PDF 생성.
법제처 공식 양식 PDF(assets/forms/form14_visit_nursing.pdf, 2025. 12. 12. 개정)를 바탕에 그대로 깔고
빈칸 위치에 기록 값만 써넣는다. 양식이 개정되면 이 파일을 바꾸고 아래 좌표를 다시 맞춘다.
방문 1건 = 양식 1부이며, 앞쪽 세 칸 중 첫 번째 칸에 기록한다.
칸에 다 들어가지 않는 내용은 자르지 않고 뒤쪽 빈 공간에 이어서 적는다.
"""
from __future__ import annotations
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app import config

FORM_PATH = config.ASSETS_DIR / "forms" / "form14_visit_nursing.pdf"
FONT = "NanumGothic"
PAGE_W, PAGE_H = 595, 841   # 공식 양식 PDF의 쪽 크기(pt)

# 좌표는 모두 양식 왼쪽 위 기준(pt). 체크박스는 □ 글자의 왼쪽 위 모서리.
CHECKBOXES = {
    "관절오그라듦예방": (180.0, 231.0), "투약관리": (271.7, 231.0),
    "기초건강관리": (322.9, 231.0), "인지훈련": (392.2, 231.0),
    "욕창관리": (180.5, 247.3), "영양관리": (238.8, 247.3), "통증관리": (292.7, 247.3),
    "배설관리": (346.0, 247.3), "당뇨발관리": (399.8, 247.3),
    "호흡기간호": (180.5, 257.3), "투석간호": (238.8, 257.3), "구강간호": (292.7, 257.3),
}
# '내용' 아래 빈 행 3개: 한 행에 (항목·시간, 세부 내용)이 두 벌 들어간다.
DETAIL_ROWS = [(269.9, 282.8), (282.8, 295.6), (295.6, 308.4)]
DETAIL_COLS = [((101.8, 175.3), (175.3, 303.4)), ((303.4, 394.3), (394.3, 537.9))]
NOTE_ROWS = [(308.4, 322.8), (322.8, 338.4), (338.4, 352.5)]
NOTE_X = (101.8, 537.9)
BACK_AREA = (106, 440)      # 뒤쪽의 빈 공간(위, 아래)
BACK_X = (62, 535)
CONTINUED = " (뒤쪽에 계속)"

_FONT_REGISTERED = False


def _ensure_fonts():
    global _FONT_REGISTERED
    if _FONT_REGISTERED:
        return
    if not config.FONT_REGULAR.exists():
        raise RuntimeError(
            f"한글 폰트 파일이 없습니다: {config.FONT_REGULAR}\n"
            "backend/assets/fonts 에 NanumGothic-Regular.ttf 를 넣어주세요."
        )
    pdfmetrics.registerFont(TTFont(FONT, str(config.FONT_REGULAR)))
    _FONT_REGISTERED = True


def _width(text: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, FONT, size)


def _wrap(text: str, size: float, max_width: float) -> list[str]:
    """폭에 맞춰 줄을 나눈다. 띄어쓰기에서 끊고, 한 낱말이 너무 길면 글자 단위로 끊는다."""
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for ch in paragraph.strip():
            if _width(line + ch, size) <= max_width:
                line += ch
                continue
            head, space, tail = line.rpartition(" ")
            if ch != " " and space and head:
                lines.append(head)
                line = tail + ch
            else:
                lines.append(line.rstrip())
                line = ch.strip()
        if line.strip():
            lines.append(line.strip())
    return lines


def _fit_lines(text: str, max_width: float, options: list[tuple[float, int]]) -> tuple[float, list[str]] | None:
    """(글자 크기, 최대 줄 수) 후보를 차례로 시도해 모두 들어가는 첫 배치를 돌려준다."""
    for size, max_lines in options:
        lines = _wrap(text, size, max_width)
        if len(lines) <= max_lines:
            return size, lines
    return None


def _date_parts(value) -> list[str]:
    parts = str(value or "")[:10].split("-")
    return parts if len(parts) == 3 else []


def _time_parts(value) -> list[str]:
    parts = str(value or "").split(":")
    return parts[:2] if len(parts) >= 2 else []


def _checked(items: list[dict] | None) -> list[dict]:
    return [it for it in items or [] if it.get("checked")]


class _Overlay:
    """양식 위에 겹칠 글자를 그린다. y 는 쪽 위쪽에서 잰 기준선(baseline) 위치."""

    def __init__(self):
        self.buffer = BytesIO()
        self.c = canvas.Canvas(self.buffer, pagesize=(PAGE_W, PAGE_H))

    def text(self, x: float, y: float, text, size: float = 9, align: str = "left", max_width: float | None = None):
        text = str(text)
        if max_width and _width(text, size) > max_width:
            size *= max_width / _width(text, size)
        self.c.setFont(FONT, size)
        draw = {"left": self.c.drawString, "center": self.c.drawCentredString, "right": self.c.drawRightString}
        draw[align](x, PAGE_H - y, text)

    def centered(self, x0: float, x1: float, y: float, text, size: float = 9):
        self.text((x0 + x1) / 2, y, text, size, "center", x1 - x0 - 4)

    def lines(self, x: float, top: float, bottom: float, size: float, lines: list[str]):
        """여러 줄을 칸 높이의 가운데에 맞춰 쓴다."""
        leading = size * 1.08
        y = (top + bottom) / 2 - leading * (len(lines) - 1) / 2 + size * 0.36
        for i, line in enumerate(lines):
            self.text(x, y + i * leading, line, size)

    def check(self, x: float, y: float):
        """□ 안에 굵은 체크 표시."""
        self.c.setLineWidth(1.4)
        self.c.setLineCap(1)
        path = self.c.beginPath()
        path.moveTo(x + 2.0, PAGE_H - (y + 4.6))
        path.lineTo(x + 4.0, PAGE_H - (y + 7.0))
        path.lineTo(x + 7.6, PAGE_H - (y + 1.8))
        self.c.drawPath(path)


def _draw_header(o: _Overlay, recipient: dict, institution: dict):
    for x0, x1, y, value in [
        (136, 226.3, 123.6, institution.get("institution_code")),
        (296, 389.7, 123.6, institution.get("name")),
        (451, 537.9, 123.6, recipient.get("ltci_grade")),
        (114, 226.3, 144.8, recipient.get("name")),
        (269, 389.7, 144.8, recipient.get("birth_date")),
        (468, 537.9, 144.8, recipient.get("ltci_number")),
    ]:
        o.centered(x0, x1, y, value or "")
    valid_until = recipient.get("doctor_order_valid_until")
    for x0, x1, value in [
        (137.9, 226.3, recipient.get("doctor_order_hospital")),
        (226.3, 303.4, recipient.get("doctor_order_issue_date")),
        (303.4, 377.8, f"~ {valid_until}" if valid_until else None),
        (377.8, 474.7, recipient.get("doctor_order_license_no")),
        (497.5, 515.4, recipient.get("visits_per_week")),
    ]:
        o.centered(x0, x1, 183, value or "")


def _draw_basics(o: _Overlay, visit: dict):
    date = _date_parts(visit.get("visit_date"))
    if date:
        for x, value in zip((96.5, 128, 155), date):
            o.text(x, 203.5, value, align="right")
    total = visit.get("total_minutes")
    total_parts = [str(total // 60), f"{total % 60:02d}"] if total else []
    for colon_x, parts in [
        (262.8, _time_parts(visit.get("start_time"))),
        (388.9, _time_parts(visit.get("end_time"))),
        (504.1, total_parts),
    ]:
        if parts:
            o.text(colon_x - 3, 203.5, parts[0], align="right")
            o.text(colon_x + 7.5, 203.5, parts[1])
    if visit.get("bp_systolic"):
        o.text(259.8, 221.5, visit["bp_systolic"], align="right")
    if visit.get("bp_diastolic"):
        o.text(270.3, 221.5, visit["bp_diastolic"])
    if visit.get("pulse"):
        o.centered(354.6, 427.3, 221.5, f"{visit['pulse']}회/분")
    if visit.get("temperature"):
        o.centered(474.7, 537.9, 221.5, f"{visit['temperature']}℃")


def _draw_care_items(o: _Overlay, visit: dict) -> list[tuple[str, str]]:
    """체크박스, 분 합계, 세부 내용 행을 채우고, 칸에 못 넣은 (제목, 내용)을 돌려준다."""
    details = []
    for key, y in [("health_management", 238.7), ("nursing_management", 259.9)]:
        items = _checked(visit.get(key))
        minutes = sum(it.get("minutes") or 0 for it in items)
        if minutes:
            o.text(152.2, y, minutes, 8.5, "center", 12.5)
        for it in items:
            name = it.get("item") or ""
            box = CHECKBOXES.get(name.replace(" ", ""))
            if box:
                o.check(*box)
            detail = (it.get("detail") or "").strip()
            if detail or it.get("minutes") or not box:
                details.append((name + (f" {it['minutes']}분" if it.get("minutes") else ""), detail))

    overflow = []
    cells = [(row, cols) for row in DETAIL_ROWS for cols in DETAIL_COLS]
    if len(details) > len(cells):
        # 마지막 칸은 안내에 쓰고 나머지 항목은 뒤쪽에 적는다.
        overflow = details[len(cells) - 1:]
        (top, bottom), (label_col, _) = cells[-1]
        o.lines(label_col[0] + 3, top, bottom, 7.5, [f"외 {len(overflow)}건 뒤쪽 기재"])
        details = details[:len(cells) - 1]
    for (label, detail), ((top, bottom), (label_col, detail_col)) in zip(details, cells):
        o.text(label_col[0] + 3, (top + bottom) / 2 + 2.9, label, 8, max_width=label_col[1] - label_col[0] - 5)
        fitted = _fit_lines(detail, detail_col[1] - detail_col[0] - 6, [(8, 1), (7, 1), (5.8, 2)])
        if fitted is None:
            overflow.append((label, detail))
            fitted = 8, ["뒤쪽에 기재"]
        o.lines(detail_col[0] + 3, top, bottom, *fitted)
    return overflow


def _draw_notes(o: _Overlay, visit: dict) -> list[tuple[str, str]]:
    # 공식 양식에는 호흡 칸이 없으므로 값이 있으면 특이사항에 적는다.
    notes = (visit.get("special_notes") or "").strip()
    if visit.get("respiration"):
        notes = f"호흡 {visit['respiration']}회/분\n{notes}"
    max_width = NOTE_X[1] - NOTE_X[0] - 8
    size, lines = _fit_lines(notes, max_width, [(9, 3), (8, 3), (7.5, 3)]) or (8, _wrap(notes, 8, max_width))
    overflow = []
    if len(lines) > len(NOTE_ROWS):
        # 셋째 줄 끝에 안내를 붙일 자리를 비우고, 남은 내용은 뒤쪽으로 넘긴다.
        third = _wrap(lines[2], size, max_width - _width(CONTINUED, size))
        overflow = [("특이사항(앞쪽에서 계속)", "\n".join(third[1:] + lines[3:]))]
        lines = lines[:2] + [third[0] + CONTINUED]
    for (top, bottom), line in zip(NOTE_ROWS, lines):
        o.lines(NOTE_X[0] + 4, top, bottom, size, [line])
    return overflow


def _draw_signatures(o: _Overlay, visit: dict, nurse: dict) -> list[tuple[str, str]]:
    o.text(179, 367.5, nurse.get("name") or "", max_width=38)
    if visit.get("nurse_signed"):
        o.text(257.5, 367.5, "서명완료", 8.5, "right")
    # 성명은 서명 여부와 별개로 적고, 입력되지 않았으면 추정하지 않고 비워 둔다.
    name = visit.get("recipient_signed_by") or ""
    # 직접 서명할 수 없을 때는 그 사유를 서명란에 적는다(양식 뒤쪽 작성방법 4).
    reason = "" if visit.get("recipient_signed") else (visit.get("recipient_sign_note") or "").strip()
    if not reason:
        o.text(400, 367.5, name, max_width=52)
        if visit.get("recipient_signed"):
            o.text(492, 367.5, "서명완료", 8.5, "right")
        return []
    fitted = _fit_lines(f"{name}\n{reason}", 92, [(8, 2), (6.5, 3)])
    if fitted is None:
        o.lines(400, 352.5, 376.4, 8, [line for line in (name, "사유 뒤쪽에 기재") if line])
        return [("수급자 또는 보호자 서명란 사유", reason)]
    o.lines(400, 352.5, 376.4, *fitted)
    return []


def _draw_back(o: _Overlay, overflow: list[tuple[str, str]]) -> None:
    """앞쪽에 다 못 적은 내용을 뒤쪽 빈 공간에 쓰고, 그래도 남으면 쪽을 더 늘린다."""
    size, leading = 9, 13.5
    lines = []
    for title, text in overflow:
        lines += [f"[{title}]"] + _wrap(text, size, BACK_X[1] - BACK_X[0]) + [""]
    y, bottom = BACK_AREA
    for line in lines:
        if y > bottom:
            o.c.showPage()
            y, bottom = 60, PAGE_H - 60
        o.text(BACK_X[0], y, line, size)
        y += leading


def generate_visit_pdf(visit: dict, recipient: dict, institution: dict | None, nurse: dict | None) -> bytes:
    """
    visit / recipient / institution / nurse 딕셔너리(Supabase row 형태)를 받아
    공식 별지 제14호서식에 값을 채운 PDF를 돌려준다.
    환자 정보가 서버에 남지 않도록 파일로 쓰지 않고 메모리에서만 만든다.
    """
    _ensure_fonts()

    o = _Overlay()
    _draw_header(o, recipient, institution or {})
    _draw_basics(o, visit)
    overflow = _draw_care_items(o, visit)
    overflow += _draw_notes(o, visit)
    overflow += _draw_signatures(o, visit, nurse or {})
    o.c.showPage()
    _draw_back(o, overflow)
    o.c.showPage()
    o.c.save()

    writer = PdfWriter(clone_from=PdfReader(FORM_PATH))
    for i, page in enumerate(PdfReader(o.buffer).pages):
        if i < len(writer.pages):
            writer.pages[i].merge_page(page)
        else:
            writer.add_page(page)
    writer.add_metadata({"/Title": "장기요양급여 제공기록지(방문간호)", "/Author": "", "/Creator": "VisiTrace"})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
