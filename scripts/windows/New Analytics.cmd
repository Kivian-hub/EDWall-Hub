@echo off
setlocal
pushd "%~dp0..\app" || exit /b 1
"%~dp0..\runtime\python.exe" -X utf8 -B -u scripts\windows_projects.py Analytics
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
