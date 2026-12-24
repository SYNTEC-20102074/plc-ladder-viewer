@echo off
rem Configure Git to use the visual ladview difftool.
rem Examples:
rem   install-git.cmd -Repo C:\work\myrepo
rem   install-git.cmd -Global -SetDefault
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-git.ps1" %*
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
