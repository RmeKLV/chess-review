@echo off
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY (where python >nul 2>&1 && set "PY=python")
if not defined PY (
  echo Python is not installed. Get it from https://www.python.org/downloads/
  echo During setup, tick "Add python.exe to PATH". Then run this again.
  pause
  exit /b 1
)
%PY% install.py --if-needed || (pause & exit /b 1)
%PY% main.py --add %* || (pause & exit /b 1)
