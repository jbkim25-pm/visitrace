"""
기존 V-Copilot 폴더의 설정(.env)과 구글 연결 파일을 새 프로그램 폴더로 복사한다. 값은 화면에 출력하지 않는다.

    python backend/scripts/import_settings.py D:/ai-agent/v-copilot

이미 있는 파일은 덮어쓰지 않는다. 복사한 파일은 .gitignore 에 있어 GitHub 에 올라가지 않는다.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
    sys.exit("기존 V-Copilot 폴더 위치를 적어주세요.")
for name in (".env", "credentials.json", "token.json", "drive_token.json"):
    source, target = Path(sys.argv[1]) / name, ROOT / name
    if target.exists():
        print(f"{name}: 이미 있어서 그대로 두었습니다.")
    elif source.exists():
        shutil.copyfile(source, target)
        print(f"{name}: 복사했습니다.")
    else:
        print(f"{name}: 기존 폴더에 없습니다.")
