@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "import psutil,webview" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
.venv\Scripts\python.exe whyslow.py || goto fail
exit /b 0
:fail
echo Check that Python 3.12 x64 and Edge WebView2 are installed. See errors above.
pause
exit /b 1
