@echo off
setlocal
cd /d "%~dp0"
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -m dofus_prix
    exit /b
)
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe -m dofus_prix
    exit /b
)
echo Installez Python 3.10 ou plus recent avec Tcl/Tk, puis relancez Dofus Prix.
pause
