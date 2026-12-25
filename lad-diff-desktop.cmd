@echo off
rem Open the native-style diff window. Pass two .lad files, or launch without
rem arguments and choose them in the import dialog.
if "%~1"=="" (
  start "" wscript.exe //nologo "%~dp0lad-diff-gui.vbs"
) else (
  start "" wscript.exe //nologo "%~dp0lad-diff-gui.vbs" "%~1" "%~2"
)
