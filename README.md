# VisiTrace 방문간호

방문간호사가 말한 내용을 글로 바꿔 장기요양급여 제공기록지(별지 제14호) 초안을 만들고, 검토·서명 확인 뒤 센터로 보내는 프로그램입니다.
기존 V-Copilot(Streamlit)의 기능을 옮기고 화면을 새로 만들었습니다. DB는 V-Copilot의 Supabase를 구조 변경 없이 그대로 씁니다.

## 구조

| 폴더 | 역할 |
|---|---|
| `frontend/` | 화면 (React). 브라우저와 휴대폰 앱이 같은 화면을 씁니다 |
| `frontend/android/` | 안드로이드 앱 (Capacitor). 화면이 꺼져도 녹음이 이어지는 기능 포함 |
| `backend/` | 서버 (Python, FastAPI). 로그인, 권한 검사, 음성→글, AI 초안, PDF, 메일, 블랙박스 |
| `db/` | DB 구조 (기존과 동일, 참고용) |
| `testdb/` | 시험할 때만 메모리에 만드는 가짜 DB |

화면과 앱은 서버하고만 통신합니다. DB·OpenAI·구글 열쇠는 서버에만 있습니다.

## PC에서 켜기

Python 3.12와 Node.js 24가 필요합니다. 처음 한 번 설정을 가져옵니다.

```powershell
py -3.12 backend/scripts/import_settings.py D:/ai-agent/v-copilot
```

그다음부터는 `start.cmd`를 실행하면 http://localhost:8000 이 열립니다. **실제 운영 DB에 연결되므로** 연습으로 쓴 기록도 그대로 저장됩니다.

- 설정 확인(읽기만 함): `backend/.venv/Scripts/python backend/scripts/check_settings.py`
- 비밀번호를 잊은 관리자: `backend/.venv/Scripts/python backend/scripts/create_account.py --login-id 아이디 --reset-password`
- 구글 계정 다시 연결: `backend/.venv/Scripts/python backend/scripts/google_oauth_setup.py`

## 시험

실제 DB, AI, 메일, 드라이브에 연결하지 않습니다. GitHub에 올릴 때마다 자동으로도 실행됩니다.

```powershell
cd backend; .venv/Scripts/python -m pytest -q
cd frontend; npm run build; npx playwright test
```

## 보안

- 모든 요청에서 서버가 로그인과 권한(역할, 소속 센터, 작성자)을 검사합니다.
- 로그인을 5번 틀리면 서버가 잠그며, 새로고침하거나 다른 기기를 써도 풀리지 않습니다.
- 30분 동안 쓰지 않으면 자동으로 로그아웃됩니다(`SESSION_IDLE_MINUTES`).
- 센터로 가는 메일에는 환자 정보와 PDF를 넣지 않습니다. 기록지 도착만 알리고 내용은 로그인해서 봅니다.
- 기록지 PDF는 메모리에서만 만들고 서버에 파일로 남기지 않습니다.
- 전송 전 녹음은 기기에 AES-256으로 암호화해 두고 전송하면 지웁니다. 블랙박스 녹음은 암호화해 올리고 30일 뒤 삭제합니다.
- 안드로이드 앱은 기기 백업과 화면 캡처를 막습니다.

## 운영 서버

`docker-compose.yml`이 프로그램과 https 인증서를 함께 켭니다. 서버에 저장소를 받고 `.env`, `token.json`, `drive_token.json`을 옮긴 뒤 `.env`에 `SITE_ADDRESS=접속주소`를 넣고 `docker compose up -d --build`를 실행합니다.
서버는 한 대로 운영합니다. 여러 대로 늘리려면 로그인 상태 저장소를 공용 DB로 바꿔야 합니다.

## 안드로이드 앱

1. 운영 서버 주소가 정해지면 GitHub 저장소 Settings → Secrets and variables → Actions → Variables 에 `VITE_API_BASE`(예: `https://app.example.kr`)를 넣습니다.
2. Actions의 "시험"이 끝나면 `VisiTrace-시험용-앱`을 내려받아 휴대폰에 설치합니다.
3. 플레이스토어 정식 출시에는 개발자 계정과 서명 키가 따로 필요합니다. 서명 키는 저장소에 올리지 마세요.
