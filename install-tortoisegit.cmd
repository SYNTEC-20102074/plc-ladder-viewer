@echo off
rem Register the visual viewer as the TortoiseGit diff viewer for .lad files.
rem   install-tortoisegit.cmd
rem   install-tortoisegit.cmd -Remove
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-tortoisegit.ps1" %*
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
