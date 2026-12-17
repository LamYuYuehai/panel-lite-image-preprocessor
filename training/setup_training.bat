@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
py -3.14 -c "import sys,struct; assert sys.version_info[:2]==(3,14) and struct.calcsize('P')==8" >nul 2>&1
if errorlevel 1 (
 echo Install Python 3.14 x64 from python.org, including the Python launcher.
 pause
 exit /b 1
)
if not exist ".venv-imprint-ml\Scripts\python.exe" py -3.14 -m venv .venv-imprint-ml
if errorlevel 1 goto failed
".venv-imprint-ml\Scripts\python.exe" -m pip install -r imprint_ml\requirements-training-lock.txt
if errorlevel 1 goto failed
echo Setup completed. Double-click run_imprint_learning.bat to start.
pause
exit /b 0
:failed
echo Setup did not complete. Keep the error above and retry after fixing it.
pause
exit /b 1
