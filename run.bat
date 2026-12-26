@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if exist "backend\main.py" goto check_python
echo ERROR: The folder "backend" with main.py was not found next to run.bat.
echo Current folder: %CD%
echo Copy the complete API Lab folder with all its sub-folders
echo (backend, ui, profiles, tests, exe_build). Do not copy only some files.
goto stop

:check_python
where python >nul 2>&1
if errorlevel 1 goto no_python

if exist ".venv\Scripts\python.exe" goto run_app

echo Creating the virtual environment in .venv
python -m venv .venv
if errorlevel 1 goto venv_failed

echo Installing requirements
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto install_failed

:run_app
echo Starting API Lab
".venv\Scripts\python.exe" -m backend.main
if errorlevel 1 goto run_failed
exit /b 0

:no_python
echo ERROR: Python was not found on PATH.
echo Install Python 3.12 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
goto stop

:venv_failed
echo ERROR: The virtual environment could not be created.
goto stop

:install_failed
echo ERROR: The requirements could not be installed. Check the internet connection.
echo Removing the incomplete .venv so the next run starts clean.
rmdir /s /q ".venv"
goto stop

:run_failed
echo ERROR: API Lab stopped with an error. Details are in data\logs\app.log

:stop
echo.
pause
exit /b 1
