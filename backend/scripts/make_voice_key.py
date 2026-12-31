"""
음성기록 암호화 키 만들기 — 최초 1회만 실행한다.

    python backend/scripts/make_voice_key.py

.env 에 VOICE_ENCRYPTION_KEY 가 없을 때만 새 키를 만들어 추가한다(이미 있으면 바꾸지 않는다).
키 값은 화면에 출력하지 않는다. 웹 배포에서는 같은 값을 운영 서버 환경변수 의 VOICE_ENCRYPTION_KEY 에 넣는다.
[주의] 키를 바꾸거나 잃어버리면 이미 올린 녹음은 들을 수 없다. 키는 안전한 곳에 따로 보관한다.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.voice_crypto import new_key  # noqa: E402

env = ROOT / ".env"
text = env.read_text(encoding="utf-8") if env.exists() else ""
if any(line.strip().startswith("VOICE_ENCRYPTION_KEY=") and line.split("=", 1)[1].strip()
       for line in text.splitlines()):
    print("이미 .env 에 VOICE_ENCRYPTION_KEY 가 있습니다. 바꾸지 않았습니다.")
    sys.exit(0)
sep = "" if not text or text.endswith("\n") else "\n"
env.write_text(text + sep + "\n# 음성기록 암호화 키 (잃어버리면 기존 녹음 복구 불가, 따로 보관)\n"
               f"VOICE_ENCRYPTION_KEY={new_key()}\n", encoding="utf-8")
print("새 암호화 키를 .env 에 추가했습니다. 같은 값을 운영 서버 환경변수 에도 넣고 따로 보관하세요.")
