"""
backend/assets/terminology_seed.json 의 의료 용어 사전을 Supabase terminology_dictionary 테이블에 적재한다.

사용법:
    python backend/scripts/seed_terminology.py
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import client  # noqa: E402

SEED_PATH = Path(__file__).resolve().parent.parent / "assets" / "terminology_seed.json"


def main():
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    db = client()
    # term은 unique 제약이 있으므로 upsert로 중복 실행해도 안전하게 처리
    result = db.from_("terminology_dictionary").upsert(data, on_conflict="term").execute()
    print(f"{len(result.data)}건 적재 완료")


if __name__ == "__main__":
    main()
