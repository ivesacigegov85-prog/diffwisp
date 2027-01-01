@echo off
setlocal
set "DIFFWISP_PYTHON=%~dp0runtime\python.exe"
if "%~1"=="" goto picker
"%DIFFWISP_PYTHON%" -I -X utf8 -m diffwisp scan "%~1" --lang zh --open
goto done
:picker
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $dialog = New-Object System.Windows.Forms.FolderBrowserDialog; $dialog.Description = 'Diffwisp - Select a Git project to review'; $dialog.ShowNewFolderButton = $false; if ($dialog.ShowDialog() -eq 'OK') { & $env:DIFFWISP_PYTHON -I -X utf8 -m diffwisp scan $dialog.SelectedPath --lang zh --open; exit $LASTEXITCODE }"
:done
if errorlevel 1 pause
