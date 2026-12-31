"""
음성 → 텍스트 변환 (STT).
[이번 세션 결정] OpenAI API 사용 (5-1 처리흐름 1~3단계 중 3-1).
"""
from __future__ import annotations
import io
from openai import OpenAI

from app import config

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        if not config.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다. .env를 확인하세요.")
        _client = OpenAI(api_key=config.OPENAI_API_KEY)
    return _client


def transcribe_audio(audio_bytes: bytes, filename: str = "recording.wav") -> str:
    """
    녹음된 오디오 바이트를 OpenAI STT 모델로 텍스트 변환한다.
    filename의 확장자로 오디오 포맷을 추정하므로 실제 포맷과 맞춰준다.
    """
    client = _get_client()
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename  # OpenAI SDK가 파일명으로 포맷을 판별함

    result = client.audio.transcriptions.create(
        model=config.OPENAI_STT_MODEL,
        file=audio_file,
        # gpt-transcribe는 language 대신 languages 목록을 받는다(openai 1.51.0에 인자가 없어 extra_body 사용)
        extra_body={"languages": ["ko"]},
        # 간호 구술 특성상 문장부호/간투사가 있어도 그대로 받아 GPT 매핑 단계에서 정리
    )
    return result.text.strip()

