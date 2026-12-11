@echo off
setlocal
cd /d "%~dp0"
rem Field Kit Setup - Windows launcher.
where py >nul 2>nul
if errorlevel 1 goto trypython
py -3 -c "import sys; sys.exit(0 if sys.version_info[:2] > (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto trypython
py -3 fieldkit_setup.py %*
goto end
:trypython
where python >nul 2>nul
if errorlevel 1 goto needpython
python -c "import sys; sys.exit(0 if sys.version_info[:2] > (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto needpython
python fieldkit_setup.py %*
goto end
:needpython
echo.
echo Field Kit Setup needs Python 3.9 or newer.
echo 1. Open https://www.python.org/downloads/windows/
echo 2. Run the installer and tick "Add python.exe to PATH".
echo 3. Double-click START-WINDOWS.bat again.
echo.
start "" "https://www.python.org/downloads/windows/"
pause
:end
if errorlevel 1 pause
