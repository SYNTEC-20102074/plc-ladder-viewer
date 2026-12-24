@echo off
rem Open one ladder program in the visual viewer: lad-view.cmd <file.lad | PLC.xml>
setlocal
set "HERE=%~dp0"
set "PYTHONUTF8=1"
python "%HERE%ladview.py" view "%~1" --open
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
