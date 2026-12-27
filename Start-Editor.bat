@echo off
title Discord Editor Bot
cd /d "%~dp0editor"
where python >nul 2>nul || (
  echo Python is missing. Please install it: https://www.python.org/downloads/
  pause
  exit /b 1
)
python server.py
if errorlevel 1 pause
