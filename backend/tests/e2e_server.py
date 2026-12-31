"""화면 시험용 서버: 시험 DB + 가짜 AI·메일·드라이브. 실제 DB와 외부 서비스에는 연결하지 않는다."""
import os
import tempfile

PORT = int(os.getenv("E2E_PORT", "8123"))
DB_PORT = os.environ["TEST_DB_PORT"] = str(PORT + 40000)
import conftest  # noqa: E402  (환경변수를 시험용으로 바꾼다)

os.environ["STATE_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "state.db")
import subprocess  # noqa: E402

db_server = subprocess.Popen(["node", str(conftest.ROOT / "testdb" / "server.mjs"), DB_PORT], stdout=subprocess.PIPE, text=True)
try:
    assert "ready" in (db_server.stdout.readline() or "")
    import fakes
    import uvicorn

    fakes.install()
    fakes.seed()
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
finally:
    db_server.terminate()
