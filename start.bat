@echo off
title Content Scout
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Content Scout needs a free tool called uv.
  echo  Install it with this command, then open start.bat again:
  echo.
  echo      winget install astral-sh.uv
  echo.
  pause
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Node.js was not found. YouTube links may not work without it.
  echo  Install it with:  winget install OpenJS.NodeJS.LTS
  echo.
)
choice /c YN /t 6 /d N /m "Update the video downloader first? Do this if links stopped working"
if errorlevel 2 goto run
uv lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs
:run
echo  Getting ready. The first time takes a few minutes.
uv sync --no-dev --inexact --quiet
if errorlevel 1 goto failed
uv run --no-sync python -m app.main
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo  Content Scout stopped because of the problem shown above.
echo  If it says the address is already in use, the app is already open at http://127.0.0.1:8420
pause
