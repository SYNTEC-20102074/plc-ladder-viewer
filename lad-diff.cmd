@echo off
rem Git difftool entry point: lad-diff.cmd <local.lad> <remote.lad>
setlocal
set "HERE=%~dp0"
set "PYTHONUTF8=1"
if defined LADVIEW_NO_OPEN (
  python "%HERE%ladview.py" diff "%~1" "%~2"
) else (
  python "%HERE%ladview.py" diff "%~1" "%~2" --open
)
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
