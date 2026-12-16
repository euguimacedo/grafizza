@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PIP_DISABLE_PIP_VERSION_CHECK=1
".venv\Scripts\python.exe" -c "import grafizza.web" >nul 2>nul
if errorlevel 1 call INSTALAR.bat
".venv\Scripts\python.exe" -m pip install --progress-bar off -q pytest
".venv\Scripts\python.exe" -m pytest -v
pause
