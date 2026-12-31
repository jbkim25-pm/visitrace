"""
방문간호 도메인 용어 사전 로딩 + 인식 불확실 구간에 대한 후보 용어 제시.
[AI 제안] 5-2: GPT를 매번 새로 호출하는 대신 서버 사전 + 유사도 매칭으로
후보를 뽑아 비용/일관성을 확보한다. 사전에서 마땅한 후보가 없으면
GPT에 후보 생성을 보조 요청하는 fallback도 제공한다 (선택적 사용).
"""
from __future__ import annotations
import json
from functools import lru_cache
from rapidfuzz import process, fuzz

from app import config, db

SEED_PATH = config.ASSETS_DIR / "terminology_seed.json"


@lru_cache(maxsize=1)
def _load_dictionary() -> list[dict]:
    """
    1순위: Supabase terminology_dictionary 테이블
    2순위(테이블이 비어있거나 접근 실패): 로컬 시드 JSON
    """
    try:
        rows = db.list_terminology()
        if rows:
            return rows
    except Exception:
        pass

    if SEED_PATH.exists():
        return json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return []


def _flatten_search_space(dictionary: list[dict]) -> list[tuple[str, str]]:
    """(검색어, 정식용어) 쌍 목록. 정식 용어 자신 + 모든 alias를 검색 대상으로 삼는다."""
    pairs = []
    for entry in dictionary:
        term = entry.get("term", "")
        pairs.append((term, term))
        for alias in entry.get("aliases", []) or []:
            pairs.append((alias, term))
    return pairs


def get_term_candidates(uncertain_phrase: str, top_k: int = 4, score_cutoff: int = 55) -> list[str]:
    """
    인식이 불확실한 구절(예: '엘튜브')에 대해 사전 기반 후보 정식 용어 목록을 반환한다.
    결과가 비어있으면 서식검토 화면에서 자유 텍스트 입력으로 fallback 한다.
    """
    dictionary = _load_dictionary()
    if not dictionary:
        return []

    search_space = _flatten_search_space(dictionary)
    choices = [s for s, _ in search_space]

    matches = process.extract(
        uncertain_phrase, choices, scorer=fuzz.WRatio, limit=top_k * 3, score_cutoff=score_cutoff
    )

    seen = set()
    candidates = []
    for matched_text, score, idx in matches:
        term = search_space[idx][1]
        if term not in seen:
            seen.add(term)
            candidates.append(term)
        if len(candidates) >= top_k:
            break
    return candidates


def reload_dictionary_cache():
    """관리 화면 등에서 용어 사전을 갱신했을 때 캐시를 비운다."""
    _load_dictionary.cache_clear()
