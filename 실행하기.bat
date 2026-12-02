@echo off
chcp 65001 >nul
setlocal
title 소소 블로그 스튜디오

cd /d "%~dp0"

echo.
echo   소소 블로그 스튜디오를 시작합니다.
echo.

set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  py -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
  if not errorlevel 1 set "PY=py"
)

if not defined PY (
  echo   파이썬을 찾지 못했습니다.
  echo.
  echo   1. https://www.python.org/downloads/ 에서 파이썬을 받아 설치하세요.
  echo   2. 설치 첫 화면의 "Add python.exe to PATH" 를 꼭 체크하세요.
  echo   3. 설치가 끝나면 이 파일을 다시 더블클릭하세요.
  echo.
  echo   이미 설치했다면 컴퓨터를 한 번 다시 시작하면 잡히는 경우가 많습니다.
  echo.
  pause
  exit /b 1
)

rem --- 새 버전이 있으면 먼저 받아 둔다. (설정·저장한 글은 건드리지 않음) ---
if exist "updater.py" (
  %PY% updater.py
  echo.
)

echo   실행 명령: %PY% server.py
echo   창을 닫으면 서버가 꺼집니다.
echo.

%PY% server.py %*
set "CODE=%ERRORLEVEL%"

if not "%CODE%"=="0" (
  echo.
  echo   서버가 정상적으로 끝나지 않았습니다. (코드 %CODE%)
  echo   위에 적힌 안내를 확인해 주세요.
  echo.
  pause
)

endlocal
