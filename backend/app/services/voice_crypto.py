"""
음성기록 파일 암호화 — 구글 드라이브에는 암호화한 파일만 올린다.

방식: AES-256-GCM (암호화와 위·변조 확인을 함께 한다)
파일 구조:  MAGIC(8바이트) + nonce(12바이트) + 암호문·인증태그
키:        설정값 VOICE_ENCRYPTION_KEY (32바이트를 URL-safe base64로 쓴 값, `python scripts/make_voice_key.py`로 만든다)

[주의] 키를 잃어버리면 이미 올라간 녹음은 누구도 되살릴 수 없다. 키는 .env나 서버의 비밀 설정에 두고 따로 안전하게 보관한다.
드라이브 계정에 직접 들어가 파일을 내려받아도 이 키가 없으면 들을 수 없다.
"""
from __future__ import annotations

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app import config

MAGIC = b"VTENC01\n"
ALGORITHM = "AES-256-GCM"
_NONCE_LEN = 12


class EncryptionKeyMissing(RuntimeError):
    """암호화 키가 설정되지 않았거나 형식이 잘못된 상태."""


def _key() -> bytes:
    raw = (config.VOICE_ENCRYPTION_KEY or "").strip()
    if not raw:
        raise EncryptionKeyMissing("음성기록 암호화 키(VOICE_ENCRYPTION_KEY)가 설정되지 않아 업로드할 수 없습니다.")
    try:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except (binascii.Error, ValueError) as e:
        raise EncryptionKeyMissing("음성기록 암호화 키(VOICE_ENCRYPTION_KEY) 형식이 잘못되었습니다.") from e
    if len(key) != 32:
        raise EncryptionKeyMissing("음성기록 암호화 키(VOICE_ENCRYPTION_KEY)는 32바이트여야 합니다.")
    return key


def new_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii").rstrip("=")


def is_encrypted(data: bytes) -> bool:
    return data[: len(MAGIC)] == MAGIC


def encrypt(data: bytes) -> bytes:
    nonce = os.urandom(_NONCE_LEN)
    return MAGIC + nonce + AESGCM(_key()).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes) -> bytes:
    """암호화 기능 이전에 올린 파일(암호화 표시 없음)은 그대로 돌려준다."""
    if not is_encrypted(blob):
        return blob
    nonce = blob[len(MAGIC): len(MAGIC) + _NONCE_LEN]
    try:
        return AESGCM(_key()).decrypt(nonce, blob[len(MAGIC) + _NONCE_LEN:], MAGIC)
    except InvalidTag as e:
        raise ValueError("녹음 파일을 복호화하지 못했습니다. 암호화 키가 바뀌었거나 파일이 손상되었습니다.") from e
