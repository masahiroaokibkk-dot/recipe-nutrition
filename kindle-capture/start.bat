@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py"
%PY% -c "import tkinter, pyautogui, PIL; from mss import MSS" >nul 2>nul
if not errorlevel 1 goto run
echo Installing required packages. Please wait...
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto failed
:run
%PY% app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo An error occurred. Please send the messages above.
pause
exit /b 1
