@echo off
setlocal
cd /d "%~dp0"
set "LAB_PYTHON=python"
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto menu
set "LAB_PYTHON=py -3"
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 goto menu
echo Python 3.10 or newer is required.
pause
exit /b 1

:menu
%LAB_PYTHON% -B station.py
exit /b %errorlevel%
