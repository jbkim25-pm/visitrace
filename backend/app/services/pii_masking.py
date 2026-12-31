"""
개인정보 가림(***) — 음성기록 녹취록을 화면이나 파일로 내보내기 전에 쓴다.

두 단계로 가린다.
1) 규칙: 주민등록번호, 전화번호, 이메일, 계좌·카드번호(숫자 10자리 이상), 생년월일로 보이는 날짜,
   그리고 DB에 등록된 사람 이름(환자·직원)을 찾는다.
2) AI: 규칙으로 못 찾는 이름(보호자 등), 주소, 기타 식별 정보를 OpenAI가 '원문 그대로의 조각' 목록으로 돌려주면
   그 조각을 *** 로 바꾼다. AI는 본문을 고쳐 쓰지 않으므로 간호 내용은 그대로 남는다.

AI 단계가 실패하면 이름·주소가 남을 수 있으므로 결과를 돌려주지 않고 예외를 낸다(MaskingFailed).
혈압(130/80), 체온, 시간, 방문 날짜처럼 간호 기록에 필요한 숫자는 가리지 않는다.
"""
from __future__ import annotations

import json
import re

from app import config
from app.services import gpt_mapping_service

MASK = "***"


class MaskingFailed(RuntimeError):
    """개인정보 가림을 끝내지 못해 결과를 보여줄 수 없는 상태."""


_PATTERNS = [
    re.compile(r"\d{6}\s*[-–]?\s*[1-8]\d{6}"),                                      # 주민등록·외국인등록번호
    re.compile(r"(?<!\d)0\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4}(?!\d)"),                 # 전화번호
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),                                   # 이메일
    re.compile(r"(?:19\d{2}|200\d|201[0-5])\s*(?:년|[-./])\s*\d{1,2}\s*(?:월|[-./])\s*\d{1,2}\s*일?"),  # 생년월일로 보이는 날짜
]
# 숫자 묶음이 하이픈·공백으로 이어진 것 중 숫자가 10자리 이상이면 계좌·카드번호로 본다.
_LONG_NUMBER = re.compile(r"(?<![\d/])\d[\d\s-]{8,}\d(?![\d/])")

_PROMPT = """다음은 방문간호 현장 녹음을 받아 적은 글이다. 이 글에서 개인을 알아볼 수 있는 정보를 모두 찾아라.
찾을 것: 사람 이름(성만 있거나 이름만 있어도 포함, 호칭은 빼고 이름 부분만), 생년월일, 나이와 함께 말한 출생 연도,
주소(시·구·동·도로명·번지·아파트 동호수 등 위치를 특정하는 부분), 계좌번호, 카드번호, 은행 계좌 정보,
전화번호, 주민등록번호, 이메일, 차량번호, 각종 고유번호(장기요양인정번호 등).
찾지 말 것: 혈압·맥박·체온·혈당 같은 측정값, 약 이름과 용량, 시간, 방문 날짜, 질병·처치 내용, 병원 종류.
반드시 원문에 나온 글자 그대로의 조각만 돌려라(띄어쓰기 포함). 없으면 빈 목록.
JSON 형식: {"items": ["조각1", "조각2"]}"""


def _rule_spans(text: str, names: list[str]) -> list[str]:
    found = [m.group(0) for p in _PATTERNS for m in p.finditer(text)]
    found += [m.group(0) for m in _LONG_NUMBER.finditer(text) if len(re.sub(r"\D", "", m.group(0))) >= 10]
    found += [n for n in names if n and len(n) >= 2 and n in text]
    return found


def _ai_spans(text: str) -> list[str]:
    try:
        res = gpt_mapping_service._get_client().chat.completions.create(
            model=config.OPENAI_MAPPING_MODEL,
            # 추론을 끄면 긴 대화에서 이름을 놓쳐 low를 쓴다(추론을 켜면 temperature는 보낼 수 없다)
            extra_body={"reasoning_effort": "low"},
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": _PROMPT}, {"role": "user", "content": text}],
        )
        items = json.loads(res.choices[0].message.content or "{}").get("items", [])
    except Exception as e:
        raise MaskingFailed(f"개인정보 가림 처리에 실패해 녹취록을 보여드리지 않습니다. 잠시 후 다시 시도해주세요. ({e})") from e
    return [s for s in items if isinstance(s, str)]


def mask(text: str, names: list[str] | None = None) -> tuple[str, int]:
    """(가린 글, 가린 곳 수). names 는 DB에서 아는 사람 이름 목록."""
    spans = _rule_spans(text, names or [])
    masked = text
    for s in sorted({s.strip() for s in spans if s.strip()}, key=len, reverse=True):
        masked = masked.replace(s, MASK)
    # 규칙으로 가린 뒤의 글을 AI에 보내 남은 이름·주소를 찾는다(알려진 번호는 이미 가려져 나가지 않는다).
    for s in sorted({s.strip() for s in _ai_spans(masked) if s.strip() and s.strip() != MASK}, key=len, reverse=True):
        masked = masked.replace(s, MASK)
    masked = re.sub(r"(?:\*\*\*\s*){2,}", MASK + " ", masked).strip()
    return masked, masked.count(MASK)
