"""
별지 제14호서식(장기요양급여 제공기록지-방문간호) 필드 스키마.
- 개발 지침서 4장 기준.
- 이 스키마는 그대로 OpenAI Structured Outputs(JSON Schema)로도 사용된다.
  (services/gpt_mapping_service.py 참고)
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class CareItem(BaseModel):
    """건강관리/간호관리 체크박스 1개 항목"""
    item: str = Field(..., description="항목명 (예: 욕창관리, 투약관리 등 별지14호 지정 항목명)")
    checked: bool = Field(default=False, description="해당 항목 수행 여부")
    minutes: Optional[int] = Field(default=None, description="소요 시간(분). 간호사가 말한 시간이 불명확하면 null")
    detail: Optional[str] = Field(default=None, description="세부 내용 (음성에서 발췌/정리한 사실 기술)")


class VisitFormData(BaseModel):
    """GPT가 STT 텍스트로부터 채우는 별지14호 방문 기록 1건"""

    # 기본(바이탈)
    bp_systolic: Optional[int] = Field(default=None, description="혈압 수축기(mmHg)")
    bp_diastolic: Optional[int] = Field(default=None, description="혈압 이완기(mmHg)")
    pulse: Optional[int] = Field(default=None, description="맥박(회/분)")
    respiration: Optional[int] = Field(default=None, description="호흡(회/분)")
    temperature: Optional[float] = Field(default=None, description="체온(°C)")

    # 건강관리 (관절오그라듦예방/투약관리/기초건강관리/인지훈련)
    health_management: list[CareItem] = Field(default_factory=list)

    # 간호관리 (욕창관리/영양관리/통증관리/배설관리/당뇨발관리/호흡기간호/투석간호/구강간호 등)
    nursing_management: list[CareItem] = Field(default_factory=list)

    # 특이사항
    special_notes: Optional[str] = Field(default=None, description="수급자 상태, 처치내용, 가족 상담·교육 등 자유 기술")

    # 전체 매핑 신뢰도(%) 및 불확실 구간
    overall_confidence: Optional[float] = Field(default=None, description="0~100 사이의 전체 AI 일치율 추정치")
    low_confidence_terms: list[str] = Field(
        default_factory=list,
        description="원문 중 의학 용어로서 인식이 불확실한 구절 목록 (예: '엘튜브')",
    )

    model_config = {"json_schema_extra": {"additionalProperties": False}}


# 별지14호 지정 체크박스 항목 (화면 표시 순서 고정) — [확정] 4-2 기준
HEALTH_MANAGEMENT_ITEMS = ["관절오그라듦예방", "투약관리", "기초건강관리", "인지훈련"]
NURSING_MANAGEMENT_ITEMS = [
    "욕창관리", "영양관리", "통증관리", "배설관리", "당뇨발관리",
    "호흡기간호", "투석간호", "구강간호",
]

# 간편 단어 추가 버튼 (음성 기록 화면, 이미지 2/6 기준) — [확정]
QUICK_TAG_WORDS = ["활력징후", "드레싱", "투약지도", "비위관", "관장처치"]
