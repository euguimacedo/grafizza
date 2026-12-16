@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PIP_DISABLE_PIP_VERSION_CHECK=1
echo ============================================================
echo  Grafizza - Producao de Adesivos : instalacao
echo ============================================================

rem --- procura o Python mais novo (3.9 ou superior) ---
set PY=
for %%V in (3.14 3.13 3.12 3.11 3.10 3.9) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo Nenhum Python 3.9 ou mais novo foi encontrado.
  echo Tentando instalar o Python 3.12 pelo winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo.
  echo Feche esta janela e rode INSTALAR.bat de novo.
  echo Se nao funcionar, instale o Python 3.12 em https://www.python.org/downloads/
  echo marcando "Add python.exe to PATH".
  pause
  exit /b 1
)
echo Usando: !PY!
!PY! --version

rem --- recria o ambiente se ele nao existir ou estiver quebrado ---
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>nul || rmdir /s /q .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Criando ambiente do programa em .venv ...
  !PY! -m venv .venv || (echo Falha ao criar o ambiente. & pause & exit /b 1)
)

echo Instalando componentes (precisa de internet so nesta etapa)...
".venv\Scripts\python.exe" -m pip install --upgrade --progress-bar off pip
".venv\Scripts\python.exe" -m pip install --upgrade --progress-bar off -r requirements.txt || (echo. & echo Falha na instalacao dos componentes. & pause & exit /b 1)

echo.
echo Verificando...
".venv\Scripts\python.exe" -c "import grafizza.web; print('OK - Grafizza pronto para uso')" || (echo Falha na verificacao. & pause & exit /b 1)
echo.
echo Criando atalhos "Grafizza" (Area de Trabalho, Menu Iniciar e pasta da automacao)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0CRIAR_ATALHO.ps1"
echo.
echo Instalacao concluida. Abra o programa pelo atalho "Grafizza" com o icone rosa.
pause
