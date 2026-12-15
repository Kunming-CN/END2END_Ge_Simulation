@echo off
setlocal
"%ProgramFiles%\nodejs\node.exe" "%~dp0tools\publish.mjs" %*
if errorlevel 1 echo Publication failed. See the error above.
pause
