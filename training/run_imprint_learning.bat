@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
set "IMPRINT_ML_PYTHON=%~dp0.venv-imprint-ml\Scripts\python.exe"
if not exist "%IMPRINT_ML_PYTHON%" (
  echo The separate learning environment is missing.
  echo Read imprint_ml\README_zh.md to create .venv-imprint-ml and install its pinned dependencies.
  echo Classic remains available through run_preprocessor.bat.
  pause
  exit /b 1
)
echo Starting the local learning page. The exact address will appear below.
echo The program stores photos, annotations and models in the local data folder.
echo Close this console to stop the local learning service.
"%IMPRINT_ML_PYTHON%" -m imprint_ml.launch %*
if errorlevel 1 pause
