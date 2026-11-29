@echo off
python "%~dp0source\main.py" --patch-ide %*
set "PATCHER_EXIT=%errorlevel%"
echo.
pause
exit /b %PATCHER_EXIT%
