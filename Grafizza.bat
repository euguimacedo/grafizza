@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title Grafizza - Producao de Adesivos
".venv\Scripts\python.exe" -c "import grafizza.web" >nul 2>nul
if errorlevel 1 (
  echo Componentes ausentes ou desatualizados. Executando a instalacao...
  call INSTALAR.bat
)
".venv\Scripts\python.exe" -m grafizza %*
if errorlevel 1 pause
