@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
set "PYTHONW_EXE=%~dp0.venv\Scripts\pythonw.exe"
set "READY_MARKER=%~dp0.venv\.f200-studio-ready"

if not exist "%PYTHON_EXE%" (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.11 -m venv .venv
        if not errorlevel 1 goto environment_ready
        py -3.12 -m venv .venv
        if not errorlevel 1 goto environment_ready
    )
    where python >nul 2>nul
    if errorlevel 1 goto python_missing
    python -c "import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 13) else 1)"
    if errorlevel 1 goto python_missing
    python -m venv .venv
    if errorlevel 1 goto setup_failed
)

:environment_ready
"%PYTHON_EXE%" -c "import struct, sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] < (3, 13) and struct.calcsize('P') == 8 else 1)"
if errorlevel 1 goto python_missing

if not exist "%READY_MARKER%" (
    echo First launch: installing F200 Studio and its Python dependencies...
    "%PYTHON_EXE%" -m pip install -e .
    if errorlevel 1 goto setup_failed
    >"%READY_MARKER%" echo ready
)

"%PYTHON_EXE%" -c "import tkinter" >nul 2>nul
if errorlevel 1 goto tkinter_missing

"%PYTHON_EXE%" -c "import cv2, numpy, PIL, f200_studio" >nul 2>nul
if errorlevel 1 (
    echo Repairing the F200 Studio Python environment...
    "%PYTHON_EXE%" -m pip install -e .
    if errorlevel 1 goto setup_failed
    >"%READY_MARKER%" echo ready
)

if not exist "%PYTHONW_EXE%" goto setup_failed
start "" "%PYTHONW_EXE%" -m f200_studio
exit /b 0

:python_missing
echo A 64-bit Python 3.11 or 3.12 installation was not found.
echo Install Python from https://www.python.org/downloads/
echo and run this file again. Tkinter must be included for the desktop application.
pause
exit /b 1

:tkinter_missing
echo Tkinter is missing. Modify or reinstall Python and include Tcl/Tk, then run this file again.
pause
exit /b 1

:setup_failed
echo F200 Studio could not be prepared or launched.
echo Check that Python 3.11 or later is installed and that this computer can download dependencies.
pause
exit /b 1
