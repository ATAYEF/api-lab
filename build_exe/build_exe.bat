@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if exist "%~dp0build_exe.py" goto have_script
echo ERROR: build_exe.py was not found next to this batch file.
echo Copy build_exe.py and launcher.py into the same folder as build_exe.bat (the folder that holds the python folder).
goto stop

:have_script
if exist "%~dp0launcher.py" goto have_launcher
echo ERROR: launcher.py was not found next to this batch file.
goto stop

:have_launcher
set "PY=%~dp0python\python.exe"
set "ROOT=%~dp0.."

if exist "%ROOT%\backend\main.py" goto have_project
echo ERROR: backend\main.py was not found next to the exe_build folder.
echo Copy the complete API Lab folder with all its sub-folders.
goto stop

:have_project
if exist "%PY%" goto have_python
echo Downloading the embeddable Python 3.12.7
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.7/python-3.12.7-embed-amd64.zip' -OutFile '%~dp0python-embed.zip'"
if errorlevel 1 goto download_failed
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -Path '%~dp0python-embed.zip' -DestinationPath '%~dp0python' -Force"
if errorlevel 1 goto download_failed
del "%~dp0python-embed.zip" >nul 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -Command "(Get-Content '%~dp0python\python312._pth') -replace '^#import site', 'import site' | Set-Content '%~dp0python\python312._pth'"
if errorlevel 1 goto stop

:have_python
"%PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto have_pip
echo Installing pip
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%~dp0get-pip.py'"
if errorlevel 1 goto download_failed
"%PY%" "%~dp0get-pip.py" --no-warn-script-location
if errorlevel 1 goto stop

:have_pip
echo Installing the requirements
"%PY%" -m pip install --disable-pip-version-check -r "%ROOT%\requirements.txt"
if errorlevel 1 goto stop

echo Building SoapLab.exe
"%PY%" "%~dp0build_exe.py"
if errorlevel 1 goto build_failed
echo.
echo Done. Send exe_build\dist\SoapLab-release.zip to users: they unzip it and run SoapLab.exe.
echo.
if not defined APILAB_NONINTERACTIVE pause
exit /b 0

:download_failed
echo ERROR: a download failed. Check the internet connection.
goto stop

:build_failed
echo ERROR: the build failed. Read the messages above.

:stop
echo.
if not defined APILAB_NONINTERACTIVE pause
exit /b 1
