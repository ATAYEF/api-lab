@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "APILAB_NONINTERACTIVE=1"
set "APILAB_GITHUB_REPOSITORY=https://github.com/ATAYEF/api-lab.git"
git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 git init --object-format=sha256
for /f "delims=" %%F in ('git rev-parse --show-object-format 2^>nul') do set "APILAB_GIT_FORMAT=%%F"
if /I "!APILAB_GIT_FORMAT!"=="sha1" (
  set "APILAB_GIT_BACKUP=.git-sha1-backup-%RANDOM%"
  echo Converting the local Git repository from SHA-1 to SHA-256...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Rename-Item -LiteralPath '.git' -NewName '!APILAB_GIT_BACKUP!'"
  if errorlevel 1 goto fail
  git init --object-format=sha256
)
git remote get-url origin >nul 2>&1
if errorlevel 1 git remote add origin "%APILAB_GITHUB_REPOSITORY%"
git branch -M main
echo Building the PyInstaller distribution...
call "%~dp0build_exe\build_exe.bat"
if errorlevel 1 goto fail
set "PY=%~dp0build_exe\python\python.exe"
"%PY%" "%~dp0tools\publish_github.py"
if errorlevel 1 goto fail
git add -f github_publish
git add backend ui tools requirements.txt README.md README-2.md LICENSE publish_github.bat build_exe/*.py build_exe/*.bat build_exe/*.spec .gitignore
git diff --cached --quiet
if not errorlevel 1 goto success
git commit -m "Publish API Lab update"
if errorlevel 1 goto fail
git stash push --include-untracked --message "API Lab local files before sync"
git pull origin main --allow-unrelated-histories --no-edit
if errorlevel 1 goto fail
git stash pop
if errorlevel 1 goto fail
git push -u origin main
if errorlevel 1 goto fail
echo GitHub publication completed.
goto success
:fail
echo.
echo Publication failed. Read the error above.
pause
exit /b 1
:success
echo.
echo Publication completed. Press any key to close.
pause
exit /b 0
