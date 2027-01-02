import datetime
import time

import fakes
from app import accounts, config, db, state

TODAY = datetime.date.today().isoformat()
RANGE = {"date_from": "2020-01-01", "date_to": "2100-01-01"}


def draft(c, recipient, **extra):
    r = c.post("/api/visits/draft", json={"recipient_id": recipient["id"], "visit_date": TODAY, "start_time": "09:00",
                                          "end_time": "09:30", "transcript": "오늘 혈압 130에 80", **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def form(visit, **changes):
    keys = ("bp_systolic", "bp_diastolic", "pulse", "respiration", "temperature", "health_management", "nursing_management",
            "special_notes", "nurse_signed", "recipient_signed", "recipient_signed_by", "recipient_sign_note", "file_name")
    return {**{k: visit[k] for k in keys}, **changes}


# --- 로그인 ---
def test_lock_survives_refresh_and_other_browser(login):
    for _ in range(5):
        assert login("nurse.a", password="wrong-pass1").last.status_code == 401
    r = login("nurse.a").last   # 새 브라우저, 맞는 비밀번호
    assert r.status_code == 429 and "초 후" in r.json()["detail"]
    state._conn.close(); state._conn = None   # 서버 재시작
    assert login("nurse.a").last.status_code == 429
    assert login("center_head.a").last.status_code == 200   # 다른 아이디는 잠기지 않는다


def test_many_people_behind_one_address_can_log_in(login):
    for _ in range(35):
        state.register_failure("center_head.a", "testclient")
        state.clear_failures("center_head.a", "testclient")
    assert login("nurse.a").last.status_code == 200


def test_wrong_role_and_inactive(login, data):
    assert login("nurse.a", role="sysadmin").last.status_code == 401
    db.update_account(data["nurse_b"]["id"], {"is_active": False})
    assert login("nurse.b").last.status_code == 401
    db.update_account(data["nurse_b"]["id"], {"is_active": True})


def test_session_cookie_logout_idle(login, monkeypatch):
    c = login("nurse.a")
    cookie = c.last.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "token" not in c.last.json()
    assert "password_hash" not in c.last.text
    token = c.cookies["vt_session"]
    assert c.get("/api/auth/me").status_code == 200
    c.post("/api/auth/logout")
    c.cookies.set("vt_session", token)
    assert c.get("/api/auth/me").status_code == 401   # 로그아웃하면 복사해 둔 토큰도 못 쓴다
    c = login("nurse.a")
    real = time.time
    monkeypatch.setattr(state.time, "time", lambda: real() + config.SESSION_IDLE_MINUTES * 60 + 5)
    assert c.get("/api/auth/me").status_code == 401


def test_app_token_and_csrf(login, data):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    body = {"role": "nurse", "login_id": "nurse.a", "password": fakes.PASSWORD}
    assert c.post("/api/auth/login", json=body).status_code == 403   # 우리 화면의 머리글이 없으면 거절
    r = c.post("/api/auth/login", json=body, headers={"X-VisiTrace-Client": "app"})
    assert "set-cookie" not in r.headers
    token = r.json()["token"]
    assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert c.get("/api/auth/me", cookies={"vt_session": token}).status_code == 401
    pre = c.options("/api/auth/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in pre.headers
    pre = c.options("/api/auth/me", headers={"Origin": "https://localhost", "Access-Control-Request-Method": "GET"})
    assert pre.headers["access-control-allow-origin"] == "https://localhost"


def test_must_change_password(login):
    c, other = login("new.nurse"), login("new.nurse")
    assert c.get("/api/recipients").status_code == 403
    assert c.post("/api/auth/password", json={"current": fakes.PASSWORD, "new": "short1"}).status_code == 400
    assert c.post("/api/auth/password", json={"current": fakes.PASSWORD, "new": "Changed123"}).status_code == 200
    assert c.get("/api/recipients").status_code == 200
    assert other.get("/api/auth/me").status_code == 401   # 다른 기기의 로그인은 끊긴다


def test_everything_needs_login(data):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, headers={"X-VisiTrace-Client": "web"})
    zero = "00000000-0000-0000-0000-000000000000"
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in ("/api/health", "/api/auth/login", "/api/auth/logout"):
            continue
        for method in methods:
            url = path
            for name in ("center_id", "account_id", "recipient_id", "visit_id", "schedule_id", "request_id", "file_id"):
                url = url.replace("{%s}" % name, zero)
            assert c.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked > 30


# --- 권한 ---
def test_other_center_is_hidden(login, data):
    vid = draft(login("nurse.a"), data["recipient_a"])
    head = login("center_head.a")
    assert head.get(f"/api/visits/{vid}").status_code == 200
    visit = head.get(f"/api/visits/{vid}").json()["visit"]
    assert head.put(f"/api/visits/{vid}", json=form(visit)).status_code == 403   # 센터장도 남의 기록지는 못 고친다
    for c in (login("nurse.b"), login("center_head.b")):
        assert c.get(f"/api/visits/{vid}").status_code == 404
        assert c.get(f"/api/visits/{vid}/pdf").status_code == 404
        assert c.put(f"/api/visits/{vid}", json=form(visit)).status_code == 404
        assert c.post(f"/api/visits/{vid}/send", json=form(visit)).status_code == 404
        assert vid not in c.get("/api/visits", params=RANGE).text
        # 다른 센터 번호를 보내도 자기 센터로 고정된다
        assert "홍길동" not in c.get("/api/recipients", params={"institution_id": data["center_a"]["id"]}).text
        assert c.patch(f"/api/recipients/{data['recipient_a']['id']}", json={"name": "바꿈"}).status_code == 404
        r = c.post("/api/visits/draft", json={"recipient_id": data["recipient_a"]["id"], "visit_date": TODAY, "start_time": "09:00",
                                              "end_time": "09:30", "transcript": "x"})
        assert r.status_code == 404
    assert login("center_head.b").post(f"/api/visits/{vid}/review", json={"reviewed": True}).status_code == 404


def test_role_limits(login, data):
    nurse, head = login("nurse.a"), login("center_head.a")
    for c in (nurse, head):
        assert c.get("/api/accounts").status_code == 403
        assert c.get("/api/voice/requests").status_code == 403
        assert c.post("/api/institutions", json={"name": "새센터"}).status_code == 403
    assert nurse.get("/api/nurses").status_code == 403
    assert head.patch(f"/api/institutions/{data['center_b']['id']}", json={"name": "뺏기"}).status_code == 403


# --- 기록지 ---
def test_record_flow(login, data):
    nurse = login("nurse.a")
    vid = draft(nurse, data["recipient_a"])
    d = nurse.get(f"/api/visits/{vid}").json()
    v = d["visit"]
    assert v["total_minutes"] == 30 and v["temperature"] == 36.5 and v["status"] == "draft"
    assert len(v["health_management"]) == 4 and len(v["nursing_management"]) == 8
    assert "처음보는항목 5분" in v["special_notes"]   # 서식에 없는 항목도 버리지 않는다
    assert d["send_to"] == "m********@example.com" and d["uncertain"][0]["candidates"]

    preview = nurse.post(f"/api/visits/{vid}/pdf", json=form(v, pulse=99))
    assert preview.content[:5] == b"%PDF-" and nurse.get(f"/api/visits/{vid}").json()["visit"]["pulse"] == 72
    assert nurse.put(f"/api/visits/{vid}", json=form(v, pulse=80)).json()["pulse"] == 80
    nurse.put(f"/api/visits/{vid}", json=form(v, pulse=80))
    assert [e["field_name"] for e in db.list_field_edits(vid)] == ["pulse"]
    assert nurse.put(f"/api/visits/{vid}", json=form(v, pulse=999)).status_code == 422

    fakes.sent_mail.clear()
    r = nurse.post(f"/api/visits/{vid}/send", json=form(v, nurse_signed=True, recipient_signed=True, file_name="../../나쁜/이름"))
    assert r.status_code == 200, r.text
    mail = fakes.sent_mail[0]
    assert set(mail) == {"to", "subject", "body"} and mail["to"] == "manager-a@example.com"
    v = nurse.get(f"/api/visits/{vid}").json()["visit"]
    for private in ("홍길동", v["visit_date"], "36.5", "기록지.pdf"):   # 메일에는 환자 정보를 넣지 않는다
        assert private not in mail["subject"] + mail["body"]
    assert "/" not in v["file_name"] and v["file_name"].endswith(".pdf")
    assert v["status"] == "sent" and v["pdf_path"] is None and v["nurse_signed_at"]

    head = login("center_head.a")
    assert head.post(f"/api/visits/{vid}/review", json={"reviewed": True, "comment": "수고하셨습니다"}).status_code == 200
    assert head.get(f"/api/visits/{vid}/audit").json()["emails"][0]["status"] == "success"
    row = next(x for x in nurse.get("/api/visits", params={**RANGE, "mine": True}).json() if x["id"] == vid)
    assert row["admin_reviewed"] and row["admin_comment"] == "수고하셨습니다" and row["recipient_name"] == "홍길동"


def test_mail_failure_is_reported_and_saved(login, data, monkeypatch):
    nurse = login("nurse.a")
    vid = draft(nurse, data["recipient_a"])
    v = nurse.get(f"/api/visits/{vid}").json()["visit"]
    monkeypatch.setattr(fakes.email_service, "send_notice", lambda *a: (_ for _ in ()).throw(RuntimeError("smtp secret detail")))
    r = nurse.post(f"/api/visits/{vid}/send", json=form(v, special_notes="고친 내용"))
    assert r.status_code == 502 and "secret" not in r.text
    after = nurse.get(f"/api/visits/{vid}").json()["visit"]
    assert after["special_notes"] == "고친 내용" and after["status"] == "draft"
    assert db.list_email_logs(vid)[0]["status"] == "failed"


def test_notice_mail_has_login_link_and_no_attachment(monkeypatch):
    import base64
    import email
    import email.policy
    import importlib.util
    from pathlib import Path
    from unittest.mock import MagicMock
    path = Path(fakes.email_service.__file__)   # 가짜로 바꾸지 않은 원래 발송 함수를 확인한다
    spec = importlib.util.spec_from_file_location("real_email_service", path)
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)
    gmail = MagicMock()
    monkeypatch.setattr(real, "build", lambda *a, **k: gmail)
    monkeypatch.setattr(real.google_auth, "credentials", lambda *a: None)
    monkeypatch.setattr(config, "SITE_URL", "https://app.example.kr")
    real.send_notice("manager@example.com", real.NOTICE_SUBJECT, real.notice_body())
    raw = gmail.users().messages().send.call_args.kwargs["body"]["raw"]
    sent = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)
    assert not sent.is_multipart() and "https://app.example.kr/records" in sent.get_content()
    monkeypatch.setattr(config, "SITE_URL", "")
    assert "http" not in real.notice_body()


def test_no_patient_file_left_on_server(login, data):
    before = {p for p in config.ROOT_DIR.rglob("*.pdf") if "node_modules" not in p.parts and ".venv" not in p.parts}
    nurse = login("nurse.a")
    vid = draft(nurse, data["recipient_a"])
    assert nurse.get(f"/api/visits/{vid}/pdf").status_code == 200
    assert {p for p in config.ROOT_DIR.rglob("*.pdf") if "node_modules" not in p.parts and ".venv" not in p.parts} == before


def test_sysadmin_must_pick_center(login, data):
    c = login("admin")
    base = {"recipient_id": data["recipient_a"]["id"], "visit_date": TODAY, "start_time": "09:00", "end_time": "09:30", "transcript": "x"}
    assert c.post("/api/visits/draft", json=base).status_code == 400
    assert c.post("/api/visits/draft", json={**base, "institution_id": data["center_b"]["id"]}).status_code == 400
    assert c.post("/api/visits/draft", json={**base, "institution_id": data["center_a"]["id"]}).status_code == 200


# --- 일정 ---
def test_schedules(login, data):
    nurse = login("nurse.a")
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    body = {"title": "정기 방문", "day": now.date().isoformat(), "start_time": "23:00", "end_time": "23:59", "alarm_minutes": 1440,
            "care_recipient_id": data["recipient_a"]["id"]}
    s = nurse.post("/api/schedules", json=body).json()
    assert s["nurse_id"] == data["nurse_a"]["id"]
    rows = nurse.get("/api/schedules", params={"date_from": body["day"], "date_to": body["day"]}).json()
    assert rows[0]["recipient_name"] == "홍길동"
    if now.hour < 23:
        assert nurse.get("/api/schedules/alarms").json()[0]["due"] is True
    assert nurse.post("/api/schedules", json={**body, "end_time": "22:00"}).status_code == 400
    assert login("center_head.b").delete(f"/api/schedules/{s['id']}").status_code == 404
    assert login("center_head.b").post("/api/schedules", json={**body, "nurse_id": data["nurse_a"]["id"]}).status_code == 403
    head = login("center_head.a")
    assert head.patch(f"/api/schedules/{s['id']}", json={**body, "nurse_id": data["nurse_a"]["id"], "title": "변경"}).json()["title"] == "변경"
    assert nurse.delete(f"/api/schedules/{s['id']}").status_code == 200


# --- 블랙박스 ---
def test_blackbox(login, data):
    nurse = login("nurse.a")
    started = int(time.time() * 1000)
    q = {"recipient_id": data["recipient_a"]["id"], "started_at": started, "duration": 65}
    r = nurse.post("/api/voice", params=q, content=b"voice-bytes", headers={"Content-Type": "audio/webm;codecs=opus"})
    assert r.status_code == 200 and "홍길동" in r.json()["file_name"]
    fid, stored = next(reversed(fakes.drive.items()))
    assert b"voice-bytes" not in stored["data"] and "홍길동" not in str(stored["meta"])   # 암호화, 이름 없음
    assert nurse.post("/api/voice", params=q, content=b"x", headers={"Content-Type": "text/html"}).status_code == 415
    row = nurse.get("/api/voice", params=RANGE).json()[0]
    assert row["id"] == fid and row["duration"] == 65
    assert nurse.get(f"/api/voice/files/{fid}/audio").content == b"voice-bytes"
    for c in (login("nurse.b"), login("center_head.b")):
        assert c.get(f"/api/voice/files/{fid}/audio").status_code == 403
        assert c.get("/api/voice", params=RANGE).json() == []
        assert c.post("/api/voice/requests", json={"file_ids": [fid], "kind": "transcript"}).status_code == 403
    assert login("center_head.b").post("/api/voice/requests", json={"file_ids": [fid], "kind": "download"}).status_code == 403
    assert nurse.post("/api/voice/requests", json={"file_ids": [fid], "kind": "download"}).status_code == 403
    assert nurse.post(f"/api/voice/files/{fid}/transcript").status_code == 403
    head = login("center_head.a")
    ask = {"file_ids": [fid], "kind": "download"}
    assert head.post("/api/voice/requests", json=ask).json() == {"added": 1, "skipped": 0}
    assert head.post("/api/voice/requests", json=ask).json() == {"added": 0, "skipped": 1}
    admin = login("admin")
    req = admin.get("/api/voice/requests").json()[0]
    assert req["requester_name"] == "김센터A"
    assert admin.post(f"/api/voice/requests/{req['id']}/decide", json={"approve": True}).status_code == 200
    assert head.get("/api/voice", params=RANGE).json()[0]["download_request"] == "approved"
    t = admin.post(f"/api/voice/files/{fid}/transcript").json()
    assert "홍길동" not in t["text"] and "010-1234" not in t["text"] and t["masked"] >= 1
    assert admin.get("/api/voice/files/nothing/audio").status_code == 404


def test_old_recordings_are_deleted(login, data):
    from app.services import voice_records
    nurse = login("nurse.a")
    q = {"recipient_id": data["recipient_a"]["id"], "started_at": int(time.time() * 1000), "duration": 1}
    nurse.post("/api/voice", params=q, content=b"old", headers={"Content-Type": "audio/webm"})
    fid = next(reversed(fakes.drive))
    fakes.drive[fid]["meta"]["createdTime"] = "2020-01-01T00:00:00Z"
    assert voice_records.purge_expired() == 1 and fid not in fakes.drive


def test_device_key_is_personal(login):
    a, b = (login(x).get("/api/voice/device-key").json()["key"] for x in ("nurse.a", "nurse.b"))
    assert len(a) == 64 and a != b


# --- 계정 관리 ---
def test_accounts(login, data):
    admin = login("admin")
    body = {"name": "추가간호", "role": "nurse", "institution_id": data["center_a"]["id"], "login_id": "Added.One", "password": "Start1234"}
    created = admin.post("/api/accounts", json=body)
    assert created.status_code == 200 and "password_hash" not in created.text
    assert admin.post("/api/accounts", json=body).status_code == 409
    assert admin.post("/api/accounts", json={**body, "login_id": "x2.nurse", "institution_id": None}).status_code == 400
    c = login("added.one", role="nurse", password="Start1234")
    assert c.last.json()["user"]["must_change_password"] is True
    off = {**body, "login_id": "added.one", "password": None, "is_active": False}
    assert admin.patch(f"/api/accounts/{created.json()['id']}", json=off).status_code == 200
    assert c.get("/api/auth/me").status_code == 401   # 사용 중지하면 바로 끊긴다
    me = data["sysadmin"]["id"]
    admin.patch(f"/api/accounts/{me}", json={"name": "시스템관리자", "role": "nurse", "login_id": "admin", "is_active": False})
    assert db.get_account(me)["role"] == "sysadmin" and db.get_account(me)["is_active"]
    assert admin.post("/api/institutions", json={"name": "다른센터"}).status_code == 409


def test_errors_hide_details(login, monkeypatch):
    c = login("nurse.a")
    monkeypatch.setattr(db, "list_recipients", lambda *_: (_ for _ in ()).throw(RuntimeError("홍길동 db password")))
    r = c.get("/api/recipients")
    assert r.status_code == 500 and "password" not in r.text


def test_old_password_format_still_works():
    import hashlib
    salt = bytes(16)
    stored = f"pbkdf2_sha256$260000${salt.hex()}${hashlib.pbkdf2_hmac('sha256', b'Old12345', salt, 260000).hex()}"
    assert accounts.verify_password("Old12345", stored) and not accounts.verify_password("old12345", stored)
