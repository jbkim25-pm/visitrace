"""환경 설정. 값은 프로젝트 루트의 .env 또는 서버의 환경변수에서만 읽는다(코드와 화면에는 열쇠를 넣지 않는다)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(Path(os.getenv("VISITRACE_ENV_FILE") or ROOT_DIR / ".env"))


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _path(name: str, default: str) -> Path:
    p = Path(_get(name, default))
    return p if p.is_absolute() else ROOT_DIR / p


APP_ENV = _get("APP_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"

# --- DB (서버 전용 열쇠. 화면이나 앱에는 절대 넣지 않는다) ---
SUPABASE_URL = _get("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = _get("SUPABASE_SERVICE_ROLE_KEY")

# --- OpenAI --- 종료 예정인 모델 이름이 설정에 남아 있으면 대체 모델로 바꿔 쓴다.
OPENAI_API_KEY = _get("OPENAI_API_KEY")
_RETIRED_MODELS = {"whisper-1": "gpt-transcribe", "gpt-4o-mini": "gpt-6-luna"}


def _model(name: str, default: str) -> str:
    value = _get(name, default)
    return _RETIRED_MODELS.get(value, value)


OPENAI_STT_MODEL = _model("OPENAI_STT_MODEL", "gpt-transcribe")
OPENAI_MAPPING_MODEL = _model("OPENAI_MAPPING_MODEL", "gpt-6-luna")

# --- Google (메일 발송 + 블랙박스 저장). 서버에서는 *_JSON 환경변수, PC에서는 파일을 쓴다 ---
GOOGLE_ACCOUNT_EMAIL = _get("GOOGLE_ACCOUNT_EMAIL", "visitrace119@gmail.com")
GMAIL_CREDENTIALS_PATH = _path("GMAIL_CREDENTIALS_PATH", "credentials.json")
GMAIL_TOKEN_PATH = _path("GMAIL_TOKEN_PATH", "token.json")
GMAIL_TOKEN_JSON = _get("GMAIL_TOKEN_JSON")
DRIVE_TOKEN_PATH = _path("DRIVE_TOKEN_PATH", "drive_token.json")
DRIVE_TOKEN_JSON = _get("DRIVE_TOKEN_JSON")

# 블랙박스 암호화 키(AES-256). 잃어버리면 기존 녹음을 들을 수 없다.
VOICE_ENCRYPTION_KEY = _get("VOICE_ENCRYPTION_KEY")
VOICE_RETENTION_DAYS = 30

# 알림 메일에 넣는 접속 주소. 운영 서버의 SITE_ADDRESS(예: app.example.kr)를 쓴다.
SITE_URL = f"https://{_get('SITE_ADDRESS')}" if _get("SITE_ADDRESS") else ""

DEFAULT_INSTITUTION_MANAGER_EMAIL = _get("DEFAULT_INSTITUTION_MANAGER_EMAIL")

# --- 로그인 유지 ---
SESSION_IDLE_MINUTES = int(_get("SESSION_IDLE_MINUTES", "30"))
SESSION_MAX_HOURS = int(_get("SESSION_MAX_HOURS", "12"))
# 로그인 상태와 실패 횟수를 두는 서버 파일. 환자 정보는 들어가지 않는다.
STATE_DB_PATH = _path("STATE_DB_PATH", "backend/data/state.db")

# 앱(Capacitor)에서 오는 요청만 다른 주소로 허용한다. 개발 중 화면 주소는 Vite 프록시를 써서 필요 없다.
CORS_ORIGINS = [o.strip() for o in _get("CORS_ORIGINS", "https://localhost,capacitor://localhost").split(",") if o.strip()]

MAX_VOICE_BYTES = 100 * 1024 * 1024
MAX_STT_BYTES = 25 * 1024 * 1024      # OpenAI 파일 한도

ASSETS_DIR = BACKEND_DIR / "assets"
FONT_REGULAR = ASSETS_DIR / "fonts" / "NanumGothic-Regular.ttf"
FRONTEND_DIST = _path("FRONTEND_DIST", "frontend/dist")


def missing_settings() -> list[str]:
    """비어 있는 설정 이름(값은 돌려주지 않는다)."""
    out = [n for n in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "OPENAI_API_KEY", "VOICE_ENCRYPTION_KEY") if not globals()[n]]
    if not GMAIL_TOKEN_JSON and not GMAIL_TOKEN_PATH.exists():
        out.append("GMAIL_TOKEN")
    if not DRIVE_TOKEN_JSON and not DRIVE_TOKEN_PATH.exists():
        out.append("DRIVE_TOKEN")
    return out
