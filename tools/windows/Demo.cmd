@echo off
setlocal
"%~dp0runtime\python.exe" -I -X utf8 -m diffwisp demo --lang zh --open
if errorlevel 1 pause
