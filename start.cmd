@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist backend\.venv ( py -3.12 -m venv backend\.venv && backend\.venv\Scripts\python -m pip install -q -r backend\requirements.txt || goto :fail )
if not exist frontend\node_modules ( pushd frontend & call npm ci || goto :fail & popd )
pushd frontend & call npm run build || goto :fail
popd
echo.
echo VisiTrace: http://localhost:8000   (끄려면 이 창에서 Ctrl+C)
start "" http://localhost:8000
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
goto :eof
:fail
echo 준비하지 못했습니다. 위의 오류를 확인하세요.
pause
