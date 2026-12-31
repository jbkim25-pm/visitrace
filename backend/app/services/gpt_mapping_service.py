"""
STT 텍스트 -> 별지 제14호 필드 구조화 매핑 (GPT).
[이번 세션 결정 + AI 제안] 5-1~5-3 처리 흐름 및 프롬프트 설계 원칙 반영.

핵심 원칙 (5-3):
- 스키마 형식으로만 응답 (Structured Outputs / JSON mode)
- 진단·예측·처방 표현 생성 금지. 간호사가 말한 사실만 정리.
- 소요시간(분)이 불명확하면 임의 추정하지 말고 null로 둔다 (간호사 직접 입력 유도).
"""
from __future__ import annotations
import json
from openai import OpenAI

from app import config
from app.schemas import VisitFormData, HEALTH_MANAGEMENT_ITEMS, NURSING_MANAGEMENT_ITEMS

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not config.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다. .env를 확인하세요.")
        _client = OpenAI(api_key=config.OPENAI_API_KEY)
    return _client


SYSTEM_PROMPT = f"""당신은 노인장기요양보험법 시행규칙 별지 제14호서식(장기요양급여 제공기록지-방문간호)의
서식 초안 작성을 돕는 보조 도구입니다. 아래 원칙을 반드시 지키세요.

1. 절대로 환자 상태를 판단하거나 예후를 예측하거나 처방을 제안하지 마세요.
   방문간호사가 말한 내용을 사실 그대로 각 필드에 정리하는 것이 유일한 역할입니다.
2. 건강관리 항목은 다음 중에서만 선택해 표시하세요: {HEALTH_MANAGEMENT_ITEMS}
   간호관리 항목은 다음 중에서만 선택해 표시하세요: {NURSING_MANAGEMENT_ITEMS}
   음성에서 언급되지 않은 항목은 checked=false로 두세요.
3. 각 항목의 소요 시간(분)은 간호사가 명확히 말한 경우에만 채우고,
   불명확하면 반드시 null로 남겨 간호사가 직접 입력하도록 하세요. 임의로 추정하지 마세요.
4. 원문에서 의학 용어로 들리지만 정확한 표기가 불확실한 구절(예: 발음이 뭉개진 처치명,
   기구명 등)은 low_confidence_terms 배열에 원문 그대로 담으세요.
5. overall_confidence는 전체 매핑에 대한 0~100 사이의 대략적 신뢰도 추정치입니다.
6. 응답은 반드시 지정된 JSON 스키마 형식으로만 하세요. 스키마 외 설명 문장을 추가하지 마세요.
"""


def _visit_form_json_schema() -> dict:
    """VisitFormData Pydantic 모델을 OpenAI Structured Outputs용 JSON 스키마로 변환."""
    schema = VisitFormData.model_json_schema()
    # OpenAI structured outputs는 $defs 참조를 포함한 표준 JSON Schema를 지원함
    return {
        "name": "visit_form_data",
        "schema": schema,
        "strict": False,  # 중첩 배열/Optional 조합 호환을 위해 완화
    }


def map_transcript_to_form(transcript: str) -> VisitFormData:
    """
    STT 원문 텍스트를 GPT에 전달해 별지14호 필드로 구조화한다.
    """
    client = _get_client()
    response = client.chat.completions.create(
        model=config.OPENAI_MAPPING_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"방문간호사 구술 원문:\n\"\"\"\n{transcript}\n\"\"\""},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": _visit_form_json_schema(),
        },
        # 추론을 끄면 합쳐 말한 시간·처치를 잘못 나눠 적어 low를 쓴다(추론을 켜면 temperature는 보낼 수 없다)
        extra_body={"reasoning_effort": "low"},
    )
    content = response.choices[0].message.content
    data = json.loads(content)
    return VisitFormData(**data)


def normalize_items(items: list[dict], fixed: list[str]) -> tuple[list[dict], list[str]]:
    """서식의 정해진 항목 순서로 맞춘다. 서식에 없는 항목은 버리지 않고 특이사항에 적을 글로 돌려준다."""
    by_name = {it["item"].replace(" ", ""): it for it in items if it.get("checked")}
    result = []
    for name in fixed:
        it = by_name.pop(name, {})
        minutes = it.get("minutes")
        result.append({"item": name, "checked": bool(it), "detail": it.get("detail") or None,
                       "minutes": minutes if minutes and 0 < minutes <= 600 else None})
    extra = [f"{it['item']}" + (f" {it['minutes']}분" if it.get("minutes") else "")
             + (f": {it['detail']}" if it.get("detail") else "") for it in by_name.values()]
    return result, extra
