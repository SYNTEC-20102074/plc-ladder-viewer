@echo off
rem Open the native-style diff window instead of a browser tab.
start "" wscript.exe //nologo "%~dp0lad-diff-gui.vbs" "%~1" "%~2"
