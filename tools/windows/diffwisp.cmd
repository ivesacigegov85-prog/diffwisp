@echo off
setlocal
"%~dp0runtime\python.exe" -I -X utf8 -m diffwisp %*
exit /b %errorlevel%
