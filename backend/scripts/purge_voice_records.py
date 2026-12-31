"""
보관 기간(30일)이 지난 음성기록을 지금 바로 정리한다. 앱도 음성기록 화면을 쓸 때 자동으로 정리하므로 꼭 실행할 필요는 없다.

    python backend/scripts/purge_voice_records.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import voice_records  # noqa: E402

print(f"삭제한 녹음: {voice_records.purge_expired()}건")
