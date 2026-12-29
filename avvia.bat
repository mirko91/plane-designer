@echo off
rem Windows (experimental, not tested by the author): double-click to start
setlocal
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\Plane Designer\env"
if not exist "%ENVDIR%\Scripts\python.exe" goto install
fc /b requirements.txt "%ENVDIR%\requirements.installed" >nul 2>&1
if errorlevel 1 goto install
goto run

:install
set "PY="
for %%v in (3.13 3.12 3.11 3.14) do if not defined PY (
  py -%%v -c "" >nul 2>&1 && set "PY=py -%%v"
)
if not defined PY (
  echo Python 3.11 to 3.14 is needed. Download it from https://www.python.org/downloads/windows/ and open this file again.
  goto fail
)
echo First start: installing the libraries. This needs an internet connection and a few minutes.
%PY% -m venv --clear "%ENVDIR%" || goto fail
"%ENVDIR%\Scripts\python.exe" -m pip install --upgrade pip -q || goto fail
"%ENVDIR%\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
copy /y requirements.txt "%ENVDIR%\requirements.installed" >nul

:run
"%ENVDIR%\Scripts\python.exe" -m planedesigner
if errorlevel 1 goto fail
exit /b 0

:fail
pause
exit /b 1
