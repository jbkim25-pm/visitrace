"""녹음 업로드 받기 — 크기를 받는 도중에 확인해 큰 파일로 서버를 멈추게 하지 못하게 한다."""
from __future__ import annotations

from fastapi import HTTPException, Request

AUDIO_TYPES = ("audio/webm", "audio/mp4", "audio/ogg", "audio/wav")


async def read_body(request: Request, limit: int) -> tuple[bytes, str]:
    mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if mime not in AUDIO_TYPES:
        raise HTTPException(415, "지원하지 않는 녹음 형식입니다.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, f"녹음 파일이 너무 큽니다(최대 {limit // 1024 // 1024}MB).")
    if not data:
        raise HTTPException(400, "녹음된 소리가 없습니다. 다시 녹음해주세요.")
    return bytes(data), mime
