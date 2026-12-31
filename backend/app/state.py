"""로그인 상태와 로그인 실패 횟수를 서버의 작은 SQLite 파일에 둔다.
- 새로고침하거나 브라우저를 바꿔도, 서버를 다시 켜도 잠금이 풀리지 않는다.
- 접속 토큰은 해시만 저장하므로 이 파일이 새어 나가도 로그인에 쓸 수 없다.
서버를 여러 대로 늘릴 때는 이 파일 대신 공용 저장소로 바꿔야 한다."""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time

from app import config

MAX_FAILURES = 5
LOCK_SECONDS = 60            # 잠길 때마다 두 배, 최대 15분
MAX_LOCK_SECONDS = 15 * 60
FORGET_AFTER = 24 * 3600     # 하루 동안 실패가 없으면 기록을 지운다
IP_MAX_FAILURES = 30         # 한 주소에서 여러 아이디를 바꿔 가며 시도하는 것을 막는다
IP_WINDOW = 10 * 60

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        config.STATE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(config.STATE_DB_PATH, check_same_thread=False, isolation_level=None)
        _conn.executescript("""
            pragma journal_mode = wal;
            create table if not exists sessions (
                token_hash text primary key, account_id text not null, is_app integer not null,
                created real not null, last_seen real not null);
            create index if not exists idx_sessions_account on sessions(account_id);
            create table if not exists login_failures (
                key text primary key, failures integer not null, locks integer not null,
                locked_until real not null, updated real not null);
        """)
    return _conn


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# --- 로그인 실패 잠금 ---
def _keys(login_id: str, ip: str) -> list[tuple[str, int]]:
    return [(_hash("id:" + login_id), MAX_FAILURES), (_hash("ip:" + ip), IP_MAX_FAILURES)]


def locked_seconds(login_id: str, ip: str) -> int:
    now = time.time()
    with _lock:
        until = [r[0] for key, _ in _keys(login_id, ip)
                 for r in _db().execute("select locked_until from login_failures where key = ?", (key,))]
    left = max(until, default=0) - now
    return int(left) + 1 if left > 0 else 0


def register_failure(login_id: str, ip: str) -> None:
    now = time.time()
    with _lock:
        db = _db()
        db.execute("delete from login_failures where updated < ?", (now - FORGET_AFTER,))
        for i, (key, limit) in enumerate(_keys(login_id, ip)):
            row = db.execute("select failures, locks, updated from login_failures where key = ?", (key,)).fetchone()
            failures, locks, updated = row or (0, 0, now)
            if i == 1 and now - updated > IP_WINDOW:
                failures = 0
            failures, until = failures + 1, 0.0
            if failures >= limit:
                until = now + min(MAX_LOCK_SECONDS, LOCK_SECONDS * 2 ** locks)
                failures, locks = 0, locks + 1
            db.execute("insert or replace into login_failures values (?, ?, ?, ?, ?)", (key, failures, locks, until, now))


def clear_failures(login_id: str, ip: str | None = None) -> None:
    """ip 를 주면(로그인 성공) 먼저 세어 둔 그 주소의 실패 1회도 되돌린다."""
    with _lock:
        _db().execute("delete from login_failures where key = ?", (_hash("id:" + login_id),))
        if ip:
            _db().execute("update login_failures set failures = max(failures - 1, 0), locked_until = 0 where key = ?",
                          (_hash("ip:" + ip),))


# --- 로그인 상태 ---
def create_session(account_id: str, is_app: bool) -> str:
    token, now = secrets.token_urlsafe(32), time.time()
    with _lock:
        _db().execute("delete from sessions where last_seen < ? or created < ?",
                      (now - config.SESSION_IDLE_MINUTES * 60, now - config.SESSION_MAX_HOURS * 3600))
        _db().execute("insert into sessions values (?, ?, ?, ?, ?)", (_hash(token), account_id, int(is_app), now, now))
    return token


def session_account(token: str, is_app: bool) -> str | None:
    """유효한 토큰이면 계정 id. 정해진 시간 동안 쓰지 않았거나 최대 시간이 지났으면 None."""
    now = time.time()
    with _lock:
        row = _db().execute("select account_id, is_app, created, last_seen from sessions where token_hash = ?",
                            (_hash(token),)).fetchone()
        if not row or bool(row[1]) != is_app:
            return None
        if now - row[3] > config.SESSION_IDLE_MINUTES * 60 or now - row[2] > config.SESSION_MAX_HOURS * 3600:
            _db().execute("delete from sessions where token_hash = ?", (_hash(token),))
            return None
        if now - row[3] > 15:
            _db().execute("update sessions set last_seen = ? where token_hash = ?", (now, _hash(token)))
        return row[0]


def end_session(token: str) -> None:
    with _lock:
        _db().execute("delete from sessions where token_hash = ?", (_hash(token),))


def end_account_sessions(account_id: str, except_token: str | None = None) -> None:
    """비밀번호 변경, 사용 중지 때 그 계정의 다른 로그인을 모두 끊는다."""
    with _lock:
        _db().execute("delete from sessions where account_id = ? and token_hash <> ?",
                      (account_id, _hash(except_token) if except_token else ""))
