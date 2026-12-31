@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist backend\.venv ( py -3.12 -m venv backend\.venv && backend\.venv\Scripts\python -m pip install -q -r backend\requirements.txt || goto :fail )
if not exist frontend\node_modules ( pushd frontend & call npm ci || goto :fail & popd )
pushd frontend & call npm run build || goto :fail
popd
echo.
echo VisiTrace: http://localhost:8000
echo 이 창을 닫으면 프로그램도 꺼집니다. 쓰는 동안 열어 두세요.
start "" /b powershell -NoProfile -Command "foreach ($i in 1..60) { try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/health -TimeoutSec 2 | Out-Null; Start-Process http://localhost:8000; break } catch { Start-Sleep 1 } }"
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
echo 프로그램이 꺼졌습니다. 다시 쓰려면 start.cmd 를 실행하세요.
pause
goto :eof
:fail
echo 준비하지 못했습니다. 위의 오류를 확인하세요.
pause
