@echo off
setlocal
chcp 65001 >nul
set "PATCHER_HOME=%~dp0"
if exist "%PATCHER_HOME%Open_AG_Patcher_Windows.exe" goto packaged
if not exist "%PATCHER_HOME%source\gui_main.py" goto missing
if exist "%PATCHER_HOME%.venv\Scripts\python.exe" (
    set "PATCHER_PYTHON=%PATCHER_HOME%.venv\Scripts\python.exe"
    goto dependencies
)
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PATCHER_PYTHON=%%P"
if defined PATCHER_PYTHON goto dependencies
for /f "delims=" %%P in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PATCHER_PYTHON=%%P"
if not defined PATCHER_PYTHON goto missing

:dependencies
"%PATCHER_PYTHON%" -c "import packaging, tkinter" >nul 2>nul
if not errorlevel 1 goto source
echo Installing the source version dependency...
"%PATCHER_PYTHON%" -m pip install --disable-pip-version-check -r "%PATCHER_HOME%source\requirements.txt"
if errorlevel 1 goto failed
"%PATCHER_PYTHON%" -c "import packaging, tkinter" >nul 2>nul
if errorlevel 1 goto failed

:source
for %%P in ("%PATCHER_PYTHON%") do set "PATCHER_PYTHONW=%%~dpPpythonw.exe"
if exist "%PATCHER_PYTHONW%" (
    start "" "%PATCHER_PYTHONW%" "%PATCHER_HOME%source\gui_main.py" %*
    exit /b 0
)
"%PATCHER_PYTHON%" "%PATCHER_HOME%source\gui_main.py" %*
if errorlevel 1 goto failed
exit /b 0

:packaged
start "" "%PATCHER_HOME%Open_AG_Patcher_Windows.exe" %*
exit /b 0

:missing
echo Download Open_AG_Patcher_Windows.exe from:
echo https://github.com/Tupopika228/AvenCores-open-antigravity-patcher/releases
echo The EXE does not require Python. For source code, install Python with Tcl/Tk.
pause
exit /b 1

:failed
echo Could not start Open AG Patcher. Use the standalone EXE from Releases.
pause
exit /b 1
