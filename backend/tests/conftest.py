import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PORT = os.getenv("TEST_DB_PORT", "54391")
# 실제 .env 를 읽지 않게 하고, 시험용 DB와 가짜 열쇠만 쓴다.
os.environ.update(
    VISITRACE_ENV_FILE=str(ROOT / "testdb" / "none.env"), SUPABASE_URL=f"http://127.0.0.1:{PORT}",
    SUPABASE_SERVICE_ROLE_KEY="test", VOICE_ENCRYPTION_KEY="A" * 43, APP_ENV="test",
    GMAIL_TOKEN_JSON="", DRIVE_TOKEN_JSON="", GMAIL_TOKEN_PATH="testdb/none.json", DRIVE_TOKEN_PATH="testdb/none.json",
)
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    os.environ["STATE_DB_PATH"] = str(tmp_path_factory.mktemp("state") / "state.db")
    server = subprocess.Popen(["node", str(ROOT / "testdb" / "server.mjs"), PORT], stdout=subprocess.PIPE, text=True)
    try:
        assert "ready" in (server.stdout.readline() or ""), "시험용 DB를 켜지 못했습니다."
        import fakes
        fakes.install()
        yield fakes.seed()
    finally:
        server.terminate()


@pytest.fixture()
def login(data):
    from fastapi.testclient import TestClient

    import fakes
    from app import state
    from app.main import app
    state._db().execute("delete from login_failures")

    def go(login_id, role=None, password=fakes.PASSWORD):
        c = TestClient(app, headers={"X-VisiTrace-Client": "web"}, raise_server_exceptions=False)
        role = role or ("sysadmin" if login_id == "admin" else "nurse" if "nurse" in login_id else "center_head")
        c.last = c.post("/api/auth/login", json={"role": role, "login_id": login_id, "password": password})
        return c
    return go
