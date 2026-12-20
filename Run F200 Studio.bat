@echo off
rem Everything the app needs is kept inside this folder, so it can be moved or
rem copied freely. A private Python is downloaded on the first launch only.
setlocal DisableDelayedExpansion
title F200 Studio
pushd "%~dp0"
if errorlevel 1 goto setup_failed
if not exist "src\f200_studio\gui.py" goto not_extracted

set "PY_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.11.18%%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
set "PY_SHA256=6d08094757f2f7a0dc7bd6f64bdbd4cab2210c4ba203344cd496b1d506c0379e"
set "PY=.runtime\python\python.exe"
set "PYW=.runtime\python\pythonw.exe"
set "ARCHIVE=.runtime\python.tar.gz"
set "READY=.runtime\ready.txt"

rem Ignore any other Python configuration on this computer.
set "PYTHONHOME="
set "PYTHONPATH=src"
set "PYTHONNOUSERSITE=1"
set "PIP_CONFIG_FILE=nul"

rem Reinstall only when missing or when the pinned dependencies have changed.
if not exist "%READY%" goto install
fc /b "%READY%" requirements-app.txt >nul 2>nul
if errorlevel 1 goto install
"%PY%" -c "import tkinter, cv2, numpy, PIL, six, pycparser, f200_studio.gui" >nul 2>nul
if errorlevel 1 goto install

:launch
start "" "%PYW%" -m f200_studio
popd
exit /b 0

:install
rem Windows limits full paths to 260 characters; components need up to 130.
set "HERE=%CD%"
if not "%HERE:~120,1%"=="" goto path_too_long
echo First launch: preparing F200 Studio. This can take a few minutes.
echo Internet is needed only this time.
echo.
if exist "%READY%" del /q "%READY%"
if exist ".runtime\python" rmdir /s /q ".runtime\python"
if exist ".runtime\python" goto in_use
if not exist ".runtime" mkdir ".runtime"
if not exist ".runtime" goto setup_failed

echo [1/3] Downloading Python...
"%SystemRoot%\System32\curl.exe" -fL --retry 3 --ssl-revoke-best-effort -# -o "%ARCHIVE%" "%PY_URL%"
if errorlevel 1 goto setup_failed
"%SystemRoot%\System32\certutil.exe" -hashfile "%ARCHIVE%" SHA256 | "%SystemRoot%\System32\findstr.exe" /i /x "%PY_SHA256%" >nul
if errorlevel 1 goto setup_failed

echo [2/3] Extracting Python...
"%SystemRoot%\System32\tar.exe" -xf "%ARCHIVE%" -C ".runtime"
if errorlevel 1 goto setup_failed
del /q "%ARCHIVE%"

echo [3/3] Installing components...
"%PY%" -m pip install --quiet --disable-pip-version-check --no-warn-script-location --only-binary :all: -r requirements-app.txt
if errorlevel 1 goto setup_failed
"%PY%" -c "import tkinter, cv2, numpy, PIL, six, pycparser, f200_studio.gui"
if errorlevel 1 goto setup_failed
copy /y requirements-app.txt "%READY%" >nul
goto launch

:not_extracted
echo The application files were not found.
echo If you downloaded a ZIP, extract the whole folder first and then run this file.
goto failed

:path_too_long
echo The folder path is too long for Windows. Move the F200 Studio folder to a
echo shorter location, such as C:\F200 Studio, and run this file again.
goto failed

:in_use
echo F200 Studio is already open. Close it and run this file again.
goto failed

:setup_failed
echo.
echo F200 Studio could not be prepared. Check the internet connection, that this
echo folder can be written to, and the message above. Then run this file again.

:failed
echo.
pause
popd
exit /b 1
